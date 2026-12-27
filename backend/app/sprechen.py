"""Die Sprechdienste des Klangwerks, erreicht über die Leitstelle: feste Stimmen (`POST /tts`, Katalog über
`GET /tts/voices`) und Klonstimmen (`POST /tts/clone` mit Referenzprobe). Beide liefern WAV, 16 Bit, 24 kHz mono, die
man beim selben Dienst abholt (`GET /tts/audio/<datei>`). Laufend geben sie den Ton schon beim Rechnen heraus (`POST
/tts/strom` oder `/tts/clone/strom`, dann `GET /tts/strom/<kennung>`). Hier wird nur übersetzt; Prüfen und Fügen macht
das Werk."""

from __future__ import annotations

import copy
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import aclosing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from appkern.leitstelle import Dienst, Leitstelle
from appkern.ton import ARBEIT

SPRACHNAMEN = {"de": "german", "en": "english", "fr": "french", "es": "spanish", "it": "italian", "pt": "portuguese",
               "ru": "russian", "zh": "chinese", "ja": "japanese", "ko": "korean"}


class KeineLeitstelle(Exception):
    """Die App ist noch nicht mit einer Leitstelle verbunden."""


@dataclass(frozen=True)
class Katalogstimme:
    name: str                 # leer: die Vorgabe des Sprechdienstes (es geht keine Stimme mit)


@dataclass(frozen=True)
class Klonstimme:
    referenz: Path            # Referenzprobe als Datei (aus der Kellerwolke geholt)
    referenztext: str
    sprache: str = "de"       # Sprache der Referenz
    modus: str = "icl"        # icl: mit Referenztext; abdruck: nur der Stimmabdruck (siehe mit_modus)


def mit_modus(stimme: "Gewaehlt", gewuenscht: str, sprache: str, sprachfremd: str) -> "Gewaehlt":
    """Wie eine Klonstimme spricht. Mit Referenztext (icl) übernimmt das Modell Klang, Sprache und Sprechweise der
    Probe; spricht die Stimme eine andere Sprache als ihre Probe, bringt das deren Akzent mit (Messung K1 18.10.2026),
    dann gilt die Einstellung `sprachfremd`. Ohne Referenztext bleibt nur der Abdruck."""
    if not isinstance(stimme, Klonstimme):
        return stimme
    modus = gewuenscht if gewuenscht != "auto" else ("icl" if stimme.sprache == sprache else sprachfremd)
    if modus == "icl" and not stimme.referenztext.strip():
        modus = "abdruck"
    return replace(stimme, modus=modus)


Gewaehlt = Katalogstimme | Klonstimme


@dataclass(frozen=True)
class Dienstnamen:
    """Kennungen der Sprechdienste bei der Leitstelle."""
    fest: str
    klon: str
    klon_laufend: str


KOPF_BYTES = 44               # so lang ist der Kopf der laufenden WAV


class UnbekanntesFormat(Exception):
    """Der Sprechdienst liefert laufenden Ton in einem anderen Format als 16 Bit, 24 kHz mono."""


async def _pcm(daten: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    """Aus der laufenden WAV die reinen Werte, immer ganze Werte zu zwei Byte, gleich wie die Leitung sie teilt."""
    rest, kopf = b"", True
    async with aclosing(daten):
        async for teil in daten:
            rest += teil
            if kopf:
                if len(rest) < KOPF_BYTES:
                    continue
                if rest[:4] != b"RIFF" or int.from_bytes(rest[24:28], "little") != ARBEIT.rate or rest[22:24] != b"\x01\x00":
                    raise UnbekanntesFormat("Der Sprechdienst liefert laufenden Ton in einem unbekannten Format")
                rest, kopf = rest[KOPF_BYTES:], False
            ganz = len(rest) - len(rest) % 2
            if ganz:
                yield rest[:ganz]
                rest = rest[ganz:]


class Sprechdienst:
    def __init__(self, leitstelle: Callable[[], Leitstelle | None], namen: Callable[[], Dienstnamen]) -> None:
        """`namen` liefert die Kennungen der Dienste (aus den Einstellungen)."""
        self._ls = leitstelle
        self._namen = namen
        self._rechner: tuple[str, ...] = ()

    def mit_rechner(self, rechner: Sequence[str]) -> "Sprechdienst":
        """Derselbe Sprechdienst als Sprechplatz: er wünscht sich die Rechner in dieser Reihenfolge. Ein Wunsch, keine
        Bindung: fällt der erste aus oder ist er belegt und ein anderer frei, weicht die Leitstelle aus."""
        neu = copy.copy(self)
        neu._rechner = tuple(rechner)
        return neu

    def _leitstelle(self) -> Leitstelle:
        ls = self._ls()
        if ls is None:
            raise KeineLeitstelle("Keine Leitstelle eingerichtet")
        return ls.mit_vorgabe(lambda: (self._rechner, None)) if self._rechner else ls

    async def rechner(self) -> list[str]:
        """Kennungen der Rechner, die jetzt einen Sprechdienst der Aufträge ausführen könnten, geladene zuerst."""
        namen = self._namen()
        orte: dict[str, bool] = {}
        for m in await self._leitstelle().modelle():
            if m.id in (namen.fest, namen.klon) and not m.extern:
                for o in m.orte:
                    if o.nutzbar:
                        orte[o.knoten] = orte.get(o.knoten, False) or o.zustand == "bereit"
        return sorted(orte, key=lambda k: (not orte[k], k))

    async def katalog(self) -> list[str]:
        antwort = await self._leitstelle().dienst(self._namen().fest).json("GET", "/tts/voices", titel="Stimmen des Katalogs")
        return [str(s) for s in antwort.get("speakers") or []]

    @staticmethod
    async def _beauftragen(dienst: Dienst, pfade: tuple[str, str], text: str, stimme: Gewaehlt, sprache: str, tempo: float,
                           titel: str) -> dict[str, Any]:
        """`pfade`: der Aufruf für feste Stimmen und der für Klonstimmen."""
        sprache_name = SPRACHNAMEN.get(sprache, "german")
        if isinstance(stimme, Katalogstimme):
            return await dienst.json("POST", pfade[0], titel=titel,
                                     json={"text": text, "language": sprache_name, "speed": tempo,
                                           **({"voice": stimme.name} if stimme.name else {})})
        with open(stimme.referenz, "rb") as referenz:
            return await dienst.json("POST", pfade[1], titel=titel,
                                     data={"text": text, "ref_text": stimme.referenztext, "language": sprache_name,
                                           "speed": str(tempo), "modus": stimme.modus},
                                     files={"ref_audio": (stimme.referenz.name, referenz, "audio/wav")})

    async def sprechen(self, text: str, stimme: Gewaehlt, sprache: str, tempo: float, ziel: Path, *, titel: str = "") -> Path:
        namen = self._namen()
        dienst = self._leitstelle().dienst(namen.fest if isinstance(stimme, Katalogstimme) else namen.klon)
        async with dienst.gebunden():         # die Datei liegt bei der Instanz, die gesprochen hat
            antwort = await self._beauftragen(dienst, ("/tts", "/tts/clone"), text, stimme, sprache, tempo, titel)
            return await dienst.herunterladen(f"/tts/audio/{antwort['filename']}", ziel, titel=titel)

    async def laufend(self, text: str, stimme: Gewaehlt, sprache: str, *, titel: str = "") -> AsyncIterator[bytes]:
        """Der Ton als reine Werte (Format ARBEIT.rate, 16 Bit, mono), während der Dienst noch rechnet. Was schiefgeht,
        bevor etwas zu hören ist, kommt als Fehler vor dem ersten Stück."""
        namen = self._namen()
        dienst = self._leitstelle().dienst(namen.fest if isinstance(stimme, Katalogstimme) else namen.klon_laufend)
        async with dienst.gebunden():
            antwort = await self._beauftragen(dienst, ("/tts/strom", "/tts/clone/strom"), text, stimme, sprache, 1.0, titel)
            werte = _pcm(dienst.strom(f"/tts/strom/{antwort['strom']}", titel=titel))
            erstes = await anext(werte, None)
        # Die Bindung gilt nur, bis der Abruf läuft: Über ein `yield` hinweg darf sie nicht offen bleiben
        async with aclosing(werte):
            if erstes is not None:
                yield erstes
                async for w in werte:
                    yield w
