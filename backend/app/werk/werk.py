"""Das Werk führt jeden Vertonungsplan aus, gleich welcher Art. Es rechnet selbst keinen Ton (der Pi liefert nur Daten):
messen, blenden, stauchen, legen und kodieren macht die Tonarbeit im Tondienst auf dem Mac; das Werk entscheidet.

1. Sprechen je Abschnitt, der nicht schon mit gleicher Prüfsumme im Zwischenspeicher liegt: lange Sätze in Stücke
   (höchstens 180 Zeichen), jedes Stück bis dreimal versuchen und prüfen (Aussetzer, Echo, gemessen an seiner lauten
   Spanne), das erste gute bleibt; scheitert die Stimme, spricht die Ersatzstimme (vermerkt). Nie bleibt etwas stumm.
   Die Stücke werden ohne Stille an den Rändern mit Gleichleistungsblende zum Abschnitt (WAV 16 Bit, 24 kHz mono).
2. Legen: Vorlesen und Dialog hintereinander mit Pausen, zeitgenau an ihre Zeiten (Stille nutzen, stauchen,
   schieben); die Zeiten rechnet das Werk, gelegt wird im Tondienst.
3. Genau einmal in das Zielformat schreiben, begrenzt auf GRENZE_PEGEL (die Mischung wird als Ganzes leiser, nie
   verzerrt), mit Wellenform.

Gesprochen wird aus einer gemeinsamen Schlange: je Sprechplatz (`plaetze`, meist einer je Rechner) nimmt ein Sprecher den
nächsten Abschnitt, sobald er frei ist; wer schneller rechnet, macht von selbst mehr. Die Reihenfolge im Ergebnis bestimmt
allein der Plan.

Abbrechen geht zwischen zwei Abschnitten. Jeder fertige Abschnitt steht sofort vollständig im Zwischenspeicher (Ton und
Bericht, `Fertiges`); nach Abbruch, Fehler oder Neustart spricht ein neuer Lauf nur den Rest (TV-21).
"""

from __future__ import annotations

import asyncio
import tempfile
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from appkern.ton import (
    ARBEIT, Aufbereiten, Blenden, Gelegt, Lage, LautWahl, Legen, Messen, Pegelverlauf, Stueck, Tonarbeit, Tonformat, wav,
)

from ..modell.plan import Abschnitt, Bericht, Plan, StimmWahl
from ..saetze import stuecke
from ..sprechen import Gewaehlt, Katalogstimme, Sprechdienst, mit_modus
from .pruefen import befund
from .zeitlage import Fenster, legen

RATE = ARBEIT.rate
VERSUCHE = 3
GRENZE_PEGEL = 0.98            # liegt die Mischung darüber, wird sie als Ganzes leiser (nie verzerrt)
BLENDE_MS = 30                 # Gleichleistungsblende zwischen den Stücken eines Abschnitts
RAND_MS = 5                    # glatte Ränder jedes gelegten Abschnitts
STILLE = LautWahl(rate=RATE, schwelle_db=-45.0, rand_ms=40)      # Stille an den Rändern eines Stücks fällt weg
ABSCHNITT = Tonformat(rate=RATE, kanaele=1, kodierung="pcm_s16le")   # Zwischenspeicher: im Browser direkt spielbar
SPEICHERFASSUNG = "s16"        # steht im Namen jeder Datei des Zwischenspeichers (ältere Fassungen gelten nicht)
WELLENFORM = 400
WELLE_MS = 100                 # Rahmen der Hüllkurve eines Abschnitts (für die Zeitachse)

Fortschritt = Callable[[float, str], Awaitable[None]]
Pruefen = Callable[[], Awaitable[None]]


@dataclass(frozen=True)
class Gutes:
    datei: Path
    von_s: float
    bis_s: float
    welle: list[int]           # Hüllkurve der lauten Spanne, je WELLE_MS ein Wert von 0 bis 100


@dataclass
class Gesprochen:
    datei: Path
    dauer_s: float
    versuche: int
    ersatz: bool
    stuecke: int
    welle: list[int]


class Fertiges(BaseModel):
    """Was neben einem fertig gesprochenen Abschnitt im Zwischenspeicher steht. Erst mit dieser Datei gilt er als
    vollständig; sie entsteht nach dem Ton."""

    bericht: Bericht
    welle: list[int] = Field(default_factory=list)      # Hüllkurve, je WELLE_MS ein Wert; ältere haben keine


def _welle(pegel: Pegelverlauf | None, von_s: float, bis_s: float) -> list[int]:
    if pegel is None:
        return []
    je_s = 1000 / pegel.rahmen_ms
    return [min(100, round(w * 100)) for w in pegel.spitze[int(von_s * je_s):max(int(bis_s * je_s), int(von_s * je_s) + 1)]]


class Werk:
    def __init__(self, ton: Tonarbeit, dienst: Sprechdienst, *, ersatzstimme: Callable[[], str],
                 sprachfremd: Callable[[], str] = lambda: "icl", plaetze: Sequence[Sprechdienst] = ()) -> None:
        """`plaetze`: die Sprechplätze, die einen Plan nebeneinander abarbeiten (ohne: nur `dienst`)."""
        self.ton = ton
        self.dienst = dienst
        self.plaetze = tuple(plaetze) or (dienst,)
        self._ersatz = ersatzstimme
        self._sprachfremd = sprachfremd

    async def _stueck(self, dienst: Sprechdienst, text: str, stimme: Gewaehlt, sprache: str, tempo: float, arbeit: Path,
                      nr: int, titel: str) -> tuple[Gutes | None, int]:
        for versuch in range(1, VERSUCHE + 1):
            roh = arbeit / f"stueck-{nr}-{versuch}.wav"
            await dienst.sprechen(text, stimme, sprache, tempo, roh, titel=titel)
            werte = (await self.ton.aufbereiten(roh, Aufbereiten(messen=Messen(laut=STILLE, pegel_ms=WELLE_MS)), [],
                                                titel=f"{titel}, prüfen")).messwerte
            laut = werte.laut
            # Die Prüfung beschreibt das ursprüngliche Sprechtempo. Gewolltes Beschleunigen ist kein Aussetzer.
            if laut is not None and befund(text, laut.dauer_s * tempo, laut.spitze) == "gut":
                return Gutes(roh, laut.von_s, laut.bis_s, _welle(werte.pegel, laut.von_s, laut.bis_s)), versuch
        return None, VERSUCHE

    async def abschnitt_sprechen(self, text: str, stimme: Gewaehlt, sprache: str, tempo: float, ziel: Path, *,
                                 titel: str = "", dienst: Sprechdienst | None = None) -> Gesprochen:
        """Spricht `text` nach `ziel` (Format ABSCHNITT), auf dem Sprechplatz `dienst`."""
        dienst = dienst or self.dienst
        gute: list[Gutes] = []
        versuche, ersatz = 0, False
        with tempfile.TemporaryDirectory(prefix="vertonung-") as ordner:
            arbeit = Path(ordner)
            for nr, teil in enumerate(stuecke(text)):
                g, n = await self._stueck(dienst, teil, stimme, sprache, tempo, arbeit, nr, titel)
                versuche = max(versuche, n)
                if g is None:
                    ersatz = True
                    g, _ = await self._stueck(dienst, teil, Katalogstimme(self._ersatz()), sprache, tempo, arbeit, nr, titel)
                if g is None:
                    raise RuntimeError(f"Auch die Ersatzstimme bleibt stumm: {teil[:60]}")
                gute.append(g)
            d = await self.ton.blenden([g.datei for g in gute],
                                       Blenden(rate=RATE, blende_ms=BLENDE_MS, format=ABSCHNITT,
                                               stuecke=[Stueck(datei=i, von_s=g.von_s, bis_s=g.bis_s) for i, g in enumerate(gute)]),
                                       ziel, titel=f"{titel}, blenden")
        return Gesprochen(datei=ziel, dauer_s=d.dauer_s, versuche=versuche, ersatz=ersatz, stuecke=len(gute),
                          welle=[w for g in gute for w in g.welle])

    async def ausfuehren(self, plan: Plan, *, stimme: Callable[[StimmWahl], Awaitable[Gewaehlt]], speicher: Path,
                         ziel: Path, format: Tonformat, fortschritt: Fortschritt, pruefen: Pruefen,
                         komfort: float, hoechstens: float, spaeter: float) -> tuple[Plan, Gelegt]:
        """Führt `plan` aus und schreibt das Ergebnis nach `ziel`; der zurückgegebene Plan trägt Prüfsummen, Dauern und
        Berichte, dazu kommt, was das Legen gemessen hat (Dauer, Wellenform). `speicher` ist der Zwischenspeicher dieses
        Plans (je Abschnitt eine Datei)."""
        speicher.mkdir(parents=True, exist_ok=True)
        plan = plan.model_copy(deep=True)
        dateien: dict[int, Path] = {}
        offen: list[tuple[Abschnitt, str]] = []
        for a in plan.abschnitte:
            soll = a.soll(plan.rolle(a.rolle), plan.sprache)
            dateien[a.nr] = abschnitt_datei(speicher, a.nr, soll)
            if not self._schon_da(a, soll, dateien[a.nr]):
                offen.append((a, soll))
        await self._schlange(plan, offen, dateien, stimme, fortschritt, pruefen)
        for a in plan.abschnitte:
            a.dauer_s = round(wav.dauer(dateien[a.nr]), 3)
        await fortschritt(1.0, "Fügen")
        auftrag = Legen(rate=RATE, lagen=self._lagen(plan, komfort, hoechstens, spaeter), rand_ms=RAND_MS,
                        mindestens_s=(plan.quelle_dauer_s or 0.0) if plan.art == "zeitgenau" else 0.0,
                        spitze=GRENZE_PEGEL, format=format, endung=ziel.suffix.lower() or ".wav", wellenform=WELLENFORM)
        gelegt = await self.ton.legen([dateien[a.nr] for a in plan.abschnitte], auftrag, ziel, titel=f"{plan.name}, fügen")
        return plan, gelegt

    @staticmethod
    def _schon_da(a: Abschnitt, soll: str, datei: Path) -> bool:
        """Liegt der Abschnitt schon fertig im Zwischenspeicher? Entweder weiß es der Plan, oder ein früherer Lauf, der
        nicht bis zum Ende kam, hat ihn vollständig abgelegt; dann übernimmt der Plan dessen Bericht."""
        if not datei.is_file():
            return False
        if a.gesprochen_als == soll:
            return True
        try:
            fertig = Fertiges.model_validate_json(beleg_datei(datei).read_bytes())
        except (OSError, ValidationError):
            return False
        a.gesprochen_als, a.bericht = soll, fertig.bericht
        return True

    async def _schlange(self, plan: Plan, offen: list[tuple[Abschnitt, str]], dateien: dict[int, Path],
                        stimme: Callable[[StimmWahl], Awaitable[Gewaehlt]], fortschritt: Fortschritt, pruefen: Pruefen) -> None:
        """Spricht alle offenen Abschnitte; jeder Sprechplatz holt sich den nächsten, sobald er frei ist. Der erste Fehler
        und das Abbrechen beenden alle Plätze."""
        if not offen:
            return
        wartend = iter(offen)
        gesamt, fertig = len(plan.abschnitte), len(plan.abschnitte) - len(offen)
        gewaehlt: dict[str, Gewaehlt] = {}
        for wahl in {plan.rolle(a.rolle).stimme.schluessel: plan.rolle(a.rolle).stimme for a, _ in offen}.values():
            gewaehlt[wahl.schluessel] = await stimme(wahl)
        await fortschritt(fertig / gesamt, f"Abschnitt {fertig + 1} von {gesamt}")

        async def platz(dienst: Sprechdienst) -> None:
            nonlocal fertig
            for a, soll in wartend:
                await pruefen()
                rolle = plan.rolle(a.rolle)
                wie = mit_modus(gewaehlt[rolle.stimme.schluessel], rolle.klonmodus, plan.sprache, self._sprachfremd())
                # Frühere Fassungen bleiben erhalten. Eine neue Synthese ist keine Löschfreigabe für Nutzeraudio.
                datei = dateien[a.nr]
                neu = datei.with_name(f"neu-{datei.name}")
                g = await self.abschnitt_sprechen(a.gesprochen(plan.sprache), wie, plan.sprache, rolle.tempo, neu,
                                                  titel=f"{plan.name}, Abschnitt {a.nr}", dienst=dienst)
                a.gesprochen_als, a.bericht = soll, Bericht(versuche=g.versuche, ersatz=g.ersatz, stuecke=g.stuecke)
                neu.replace(datei)
                beleg_datei(datei).write_text(Fertiges(bericht=a.bericht, welle=g.welle).model_dump_json(), encoding="utf-8")
                fertig += 1
                if fertig < gesamt:
                    await fortschritt(fertig / gesamt, f"Abschnitt {fertig + 1} von {gesamt}")

        sprecher = [asyncio.create_task(platz(d)) for d in self.plaetze[:len(offen)]]
        try:
            await asyncio.gather(*sprecher)
        finally:
            for t in sprecher:
                t.cancel()
            await asyncio.gather(*sprecher, return_exceptions=True)

    def _lagen(self, plan: Plan, komfort: float, hoechstens: float, spaeter: float) -> list[Lage]:
        """Wohin jeder Abschnitt kommt (Nummer der Datei wie die Abschnitte). Vorlesen und Dialog: hintereinander, nach
        jedem seine Pause; zeitgenau nach der Zeitlage, die auch in den Bericht geht."""
        if plan.art != "zeitgenau":
            lagen, beginn = [], 0.0
            for i, a in enumerate(plan.abschnitte):
                lagen.append(Lage(datei=i, beginn_s=round(beginn, 4)))
                beginn += (a.dauer_s or 0.0) + a.pause_danach_s
            return lagen
        fenster = [Fenster(a.start or 0.0, a.ende or 0.0, a.dauer_s or 0.0) for a in plan.abschnitte]
        lagen = []
        for i, (a, lage) in enumerate(zip(plan.abschnitte, legen(fenster, quelle_ende=plan.quelle_dauer_s, komfort=komfort,
                                                                hoechstens=hoechstens, spaeter=spaeter))):
            lagen.append(Lage(datei=i, beginn_s=lage.beginn, stauchung=lage.stauchung if lage.stauchung > 1.0001 else 1.0))
            a.bericht = (a.bericht or Bericht()).model_copy(update={"weg": lage.weg, "stauchung": lage.stauchung,
                                                                    "versatz_s": lage.versatz_s})
        return lagen


def abschnitt_datei(speicher: Path, nr: int, soll: str) -> Path:
    """Gesprochener Abschnitt im Zwischenspeicher eines Plans, je Prüfsumme eine Datei."""
    return speicher / f"{nr:05d}-{soll}.{SPEICHERFASSUNG}.wav"


def beleg_datei(datei: Path) -> Path:
    """Der Bericht neben einem gesprochenen Abschnitt (`Fertiges`)."""
    return datei.with_suffix(".json")


def ziel_format(art: str, format: str, mp3_bitrate: str, quelle: Tonformat | None) -> tuple[Tonformat, str]:
    """(Format, Endung) des Ergebnisses: zeitgenau in Rate und Kanälen der Quelle (WAV, oder AAC als M4A für lange
    Videos), sonst wie eingestellt, mono 24 kHz."""
    if art == "zeitgenau" or format in ("wie_quelle", "m4a"):
        q = quelle or Tonformat(rate=RATE, kanaele=1, kodierung="pcm_s16le")
        if format == "m4a":
            return Tonformat(rate=q.rate, kanaele=q.kanaele, kodierung="aac", bitrate="192k"), ".m4a"
        return Tonformat(rate=q.rate, kanaele=q.kanaele, kodierung="pcm_s16le"), ".wav"
    return {
        "mp3": (Tonformat(rate=RATE, kanaele=1, kodierung="libmp3lame", bitrate=mp3_bitrate), ".mp3"),
        "wav": (Tonformat(rate=RATE, kanaele=1, kodierung="pcm_s16le"), ".wav"),
        "flac": (Tonformat(rate=RATE, kanaele=1, kodierung="flac"), ".flac"),
        "ogg": (Tonformat(rate=RATE, kanaele=1, kodierung="libopus", bitrate="48k"), ".ogg"),
    }[format]
