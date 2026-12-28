"""Die fachlichen Teile der Vertonung, einmal verdrahtet: Ablage (Stimmen, Pläne), Verzeichnis, Sprechdienst, Werk,
Ton. Aufträge und Schnittstelle bekommen dieses eine Objekt statt vieler einzelner Abhängigkeiten."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from appkern.anmeldung import Konto
from appkern.app import Begleiter, Geruest
from appkern.auftraege import Auftrag
from appkern.einstellungen import Angebot, Option
from appkern.kellerwolke import Kellerwolke, KellerwolkeFehler, NichtGefunden
from appkern.leitstelle import LeitstellenFehler, hoeren
from appkern.ton import TonDienst

from .ablage import orte
from .ablage.plaene import Plaene
from .ablage.stimmen import KeineKellerwolke, Stimmen, zugang
from .dienstablage import Ablage, DienstAblage
from .referenz import WortZeit
from .einstellungen import NUR_EINZELN, AppEinstellungen
from .modell.plan import StimmWahl
from .modell.stimme import Stimme
from .sprechen import Dienstnamen, Gewaehlt, Katalogstimme, KeineLeitstelle, Klonstimme, Sprechdienst, mit_modus
from .tempo import Sprechtempo
from .transkription.teile import Teile as Transkription
from .vertonungen.eigene import Eigene
from .vertonungen.liste import Vertonungen
from .vertonungen.tubevault import TubeVault
from .verzeichnis import Verzeichnis
from .werk.werk import Werk
from .zeitachse import Zeitachse, zeitachse

if TYPE_CHECKING:
    from .geduld import Geduld


class _Alle:
    """Freigabe aller privaten Stimmen (Menschen und Apps, die als Ganzes auf der Erlaubnisliste stehen)."""

    def __repr__(self) -> str:
        return "ALLE"


ALLE = _Alle()
PrivatFreigabe = _Alle | frozenset[str]
"""ALLE oder die Kennungen der einzeln freigegebenen privaten Stimmen (leer: keine)."""


def rufende_app(konto: Konto | None) -> str | None:
    """Die App hinter einem Aufruf, ob mit ihrem eigenen Schlüssel oder im Auftrag eines Menschen, dessen Sitzung sie auf
    seinen Klick mitschickt; None nur für Menschen in der eigenen Oberfläche. Rechte richten sich nach dieser App, nicht
    nach dem Menschen dahinter (HELF-78)."""
    if konto is None:
        return None
    return konto.app or konto.im_auftrag


class KeinRechtAufStimme(Exception):
    """Eine fremde App wollte eine private Stimme nutzen, ohne auf der Erlaubnisliste zu stehen."""


FRISTEN_TAKT_S = 3600
VORGABE = "Vorgabe des Sprechdienstes"
PROBESATZ = "Guten Tag, so klinge ich, wenn ich dir etwas vorlese."      # Hörprobe der Katalogstimmen


def _freigabe_app(o: Option) -> Option:
    """Eine App zur Freigabe: Wert klein wie in der Erlaubnisliste, Name wie in der Kellerwolke."""
    wert = o.wert.strip().lower()
    hinweise = [h for h in (o.hinweis, "nur einzelne Stimmen" if wert == NUR_EINZELN else "") if h]
    return Option(wert=wert, titel=o.titel, hinweis=", ".join(hinweise))


class Teile(Begleiter):
    def __init__(self, geruest: Geruest[AppEinstellungen]) -> None:
        self.geruest = geruest
        e = lambda: geruest.einstellungen.stand  # noqa: E731
        self.stimmen = Stimmen(lambda: geruest.kellerwolke, geruest.daten / "referenzen")
        self.plaene = Plaene(lambda: geruest.kellerwolke)
        self.verzeichnis = Verzeichnis(geruest.db)
        self.tempo = Sprechtempo(geruest.db, lambda: e().sprechtempo)
        self.dienstablage = DienstAblage(geruest.db)
        geruest.einstellungen.anbieten("uebersetzen_modell", geruest.leitstelle_angebot("uebersetzen"))
        geruest.einstellungen.anbieten("dienst_sprechen", geruest.leitstelle_angebot("stimme"))
        geruest.einstellungen.anbieten("dienst_klonen", geruest.leitstelle_angebot("stimme_klonen"))
        geruest.einstellungen.anbieten("dienst_klonen_laufend", geruest.leitstelle_angebot("stimme_klonen"))
        geruest.einstellungen.anbieten("dienst_hoeren", geruest.leitstelle_angebot("hoeren"))
        geruest.einstellungen.anbieten("schneiden_dienst", geruest.leitstelle_angebot("sprecher_trennen"))
        geruest.einstellungen.anbieten("dienst_hintergrund", geruest.leitstelle_angebot("stimme_entfernen"))
        geruest.einstellungen.anbieten("dienst_ton", geruest.leitstelle_angebot("ton"))
        geruest.einstellungen.anbieten("stimme_vorgabe", self.katalog_angebot)
        geruest.einstellungen.anbieten("ersatzstimme", self.katalog_angebot)
        geruest.einstellungen.anbieten("private_stimmen_fuer", self.freigabe_angebot)
        self.ton = TonDienst(lambda: geruest.leitstelle, lambda: e().dienst_ton)     # Tonarbeit nur auf dem Mac
        self.tubevault = TubeVault(self, lambda: geruest._transport)
        self.vertonungen = Vertonungen([Eigene(self), self.tubevault])
        geruest.verbindung_anmelden("TubeVault", self.tubevault.pruefen, wahlweise=True)
        self.transkription = Transkription(geruest, ausgenommen=(orte.DIENST,))
        self._probesperren: dict[str, asyncio.Lock] = {}
        self._fristen: asyncio.Task | None = None
        self._zahlen: asyncio.Task | None = None
        self.dienst = Sprechdienst(lambda: geruest.leitstelle, lambda: Dienstnamen(e().dienst_sprechen, e().dienst_klonen, e().dienst_klonen_laufend))

    async def starten(self) -> None:
        await self.verzeichnis.einrichten()
        await self.tempo.einrichten()
        await self.dienstablage.einrichten()
        self._fristen = asyncio.create_task(self._fristen_wahren())
        self._zahlen = asyncio.create_task(self._zahlen_nachrechnen())

    async def stoppen(self) -> None:
        for lauf in (self._fristen, self._zahlen):
            if lauf:
                lauf.cancel()
        await self.tubevault.schliessen()

    async def katalogprobe(self, name: str) -> Path:
        """Hörprobe einer Katalogstimme: einmal gesprochen, danach liegt sie hier. Ein anderer Sprechdienst spricht neu."""
        kennung = hashlib.sha256(f"{self.einstellungen.dienst_sprechen}/{name}/{PROBESATZ}".encode()).hexdigest()[:32]
        ziel = self.geruest.daten / "katalogproben" / f"{kennung}.wav"
        async with self._probesperren.setdefault(kennung, asyncio.Lock()):
            if not ziel.is_file():
                ziel.parent.mkdir(parents=True, exist_ok=True)
                neu = ziel.with_suffix(".neu")
                await self.dienst.sprechen(PROBESATZ, Katalogstimme(name), "de", 1.0, neu, titel=f"Hörprobe {name}")
                neu.replace(ziel)
        return ziel

    async def zeitachse(self, plan_id: UUID, anfrage: UUID | None = None) -> Zeitachse:
        plan, _ = await self.plaene_fuer(anfrage).lesen(plan_id)
        return await zeitachse(plan, self.speicher(plan_id), self.einstellungen)

    async def dienst_wegraeumen(self, a: Ablage) -> None:
        """Aufnahme eines Dienstauftrags samt Begleitern (Transkript, Plan, Ergebnis) in den Papierkorb der Kellerwolke,
        dazu Eintrag im Verzeichnis und Zwischenspeicher des Plans."""
        try:
            await self.zugang().loeschen(a.haupt_id)
        except NichtGefunden:
            pass                                   # schon weg (etwa von Hand)
        if a.plan_id:
            await self.verzeichnis.entfernen(a.plan_id)
            shutil.rmtree(self.speicher(a.plan_id), ignore_errors=True)
        await self.dienstablage.austragen(a.auftrag_id)

    async def dienst_fortsetzen(self, a: Ablage, *, von: str | None = None) -> Auftrag:
        """Einen gescheiterten, abgebrochenen oder unterbrochenen Dienstauftrag weiterführen: Transkript, Übersetzung und
        gesprochene Abschnitte gelten weiter, die Aufnahme bleibt dieselbe (TV-21)."""
        neu = await self.geruest.auftraege.wiederholen(a.auftrag_id, von=von)
        await self.dienstablage.uebergeben(a.auftrag_id, neu.id)
        return neu

    async def _zahlen_nachrechnen(self) -> None:
        """Einmal nach dem Start: Einträge, deren Zahlen nach einer älteren Synthesefassung gerechnet sind, aus ihren
        Plänen nachrechnen (HELF-644). Was sich nicht lesen lässt (etwa eine geschlossene Anfrage), bleibt, wie es ist."""
        for e in await self.verzeichnis.nachzurechnen():
            try:
                plan, _ = await self.plaene_fuer(e.anfrage_id).lesen(e.id)
                await self.verzeichnis.nachrechnen(plan, e.id)
            except Exception as f:  # noqa: BLE001 - beim Öffnen oder nächsten Start wieder
                logging.getLogger("vertonung").info("Verzeichnis: %s nicht nachgerechnet (%s)", e.id, f)
        for e in await self.verzeichnis.alle():          # Einträge von vor 0.29 kennen die Größe ihres Ergebnisses nicht
            if e.ergebnis_id is None or e.ergebnis_groesse is not None:
                continue
            try:
                await self.verzeichnis.groesse_nachtragen(e.id, (await self.zugang(e.anfrage_id).knoten(e.ergebnis_id)).groesse or 0)
            except Exception as f:  # noqa: BLE001 - beim nächsten Start wieder
                logging.getLogger("vertonung").info("Verzeichnis: Größe von %s nicht gelesen (%s)", e.id, f)

    async def _fristen_wahren(self) -> None:
        """Stündlich: was nicht bleiben soll und nicht abgeholt wurde, nach der Frist wegräumen (nie, solange der
        Auftrag noch läuft)."""
        while True:
            await asyncio.sleep(FRISTEN_TAKT_S)
            try:
                for a in await self.dienstablage.faellige():
                    if (await self.geruest.auftraege.holen(a.auftrag_id)).zustand in ("wartet", "laeuft"):
                        continue
                    await self.dienst_wegraeumen(a)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - die Kellerwolke kann kurz fehlen; in einer Stunde wieder
                logging.getLogger("vertonung").warning("Dienstablage: Wegräumen nach Frist gescheitert", exc_info=True)

    # --- Auswahl in den Einstellungen: Stimmen und Apps aus dem System, nie eingetippt ----------------------------------

    async def katalog_angebot(self) -> Angebot:
        """Feste Stimmen, jedes Mal vom Sprechdienst (über die Leitstelle); leer heißt seine Vorgabe."""
        optionen = [Option(wert="", titel=VORGABE, hinweis="wie der Sprechdienst es vorgibt")]
        try:
            namen = await self.dienst.katalog()
        except KeineLeitstelle:
            return Angebot(optionen=optionen, eigener_wert=False, stand="Leitstelle noch nicht eingerichtet (Reiter Verbindungen)")
        except LeitstellenFehler as f:
            return Angebot(optionen=optionen, eigener_wert=False, stand=f"Sprechdienst antwortet nicht: {f.meldung}")
        return Angebot(optionen=optionen + [Option(wert=n, titel=n, hinweis="Katalog") for n in namen], eigener_wert=False,
                       stand=f"gefunden: {len(namen)} Stimmen im Katalog")

    async def freigabe_angebot(self) -> Angebot:
        """Freigabe privater Stimmen als Paare: die Apps aus den Zugängen der Kellerwolke (desselben Kontos) und die
        privaten Stimmen mit Namen. Gespeichert wird `app` oder `app:<Kennung>`, klein
        geschrieben wie bisher."""
        apps, stand = await self.geruest.kellerwolke_apps()
        optionen = [_freigabe_app(o) for o in apps]
        try:
            privat = await self.stimmen.alle("privat")
        except (KellerwolkeFehler, KeineKellerwolke) as f:
            privat, stand = [], " ".join(x for x in (stand, f"Private Stimmen ließen sich nicht lesen: {f}") if x)
        zweite = [Option(wert=s.id.lower(), titel=s.name, hinweis="private Stimme") for s in privat]
        return Angebot(optionen=optionen, zweite=zweite, eigener_wert=False, stand=stand)

    @property
    def einstellungen(self) -> AppEinstellungen:
        return self.geruest.einstellungen.stand

    async def sprechplaetze(self) -> list[Sprechdienst]:
        """Je Rechner mit Sprechdienst ein Sprechplatz, höchstens so viele wie eingestellt; jeder wünscht sich zuerst einen
        anderen Rechner. Ohne Auskunft der Leitstelle bleibt es bei einem (das Sprechen selbst wartet dann geduldig)."""
        try:
            rechner = await self.dienst.rechner()
        except (LeitstellenFehler, KeineLeitstelle):
            rechner = []
        anzahl = min(len(rechner), self.einstellungen.sprechplaetze)
        if anzahl < 2:
            return [self.dienst]
        return [self.dienst.mit_rechner(rechner[i:] + rechner[:i]) for i in range(anzahl)]

    def werk(self, geduld: "Geduld | None" = None, plaetze: Sequence[Sprechdienst] = ()) -> Werk:
        """Ein Werk mit den aktuellen Einstellungen (Ersatzstimme, Klonweg für fremde Sprachen); in einem Auftrag mit
        `geduld` (Tondienst und Sprechen warten, solange die Leitstelle gerade nicht kann) und seinen Sprechplätzen."""
        from .geduld import GeduldigesSprechen
        ton = geduld.ton(self.ton) if geduld else self.ton

        def wartend(d: Sprechdienst):
            return GeduldigesSprechen(d, geduld) if geduld else d
        return Werk(ton, wartend(self.dienst), plaetze=[wartend(d) for d in plaetze], ersatzstimme=lambda: self.einstellungen.ersatzstimme,
                    sprachfremd=lambda: self.einstellungen.klonen_sprachfremd)

    @property
    def arbeit(self) -> Path:
        return self.geruest.daten / "arbeit"

    def speicher(self, plan_id: UUID | str) -> Path:
        """Zwischenspeicher eines Plans: je Abschnitt eine Datei im Arbeitsformat."""
        return self.geruest.daten / "abschnitte" / str(plan_id)

    def zugang(self, anfrage: UUID | None = None) -> Kellerwolke:
        kw = zugang(lambda: self.geruest.kellerwolke)
        return kw.mit_anfrage(anfrage) if anfrage else kw

    def plaene_fuer(self, anfrage: UUID | None = None) -> Plaene:
        return self.plaene.fuer(self.zugang(anfrage)) if anfrage else self.plaene

    def private_freigabe(self, konto: Konto | None) -> PrivatFreigabe:
        """Welche privaten Stimmen der Aufrufer nutzen darf. Menschen in der eigenen Oberfläche alle; Apps nach der
        Erlaubnisliste, auch im Auftrag eines Menschen: ein Eintrag `app` gibt alle privaten Stimmen frei,
        `app:<Kennung der Stimme>` genau diese eine. Der Medienpool bekommt nie alle (keine Stimmen von Freunden im
        Spiel), nur einzeln eingetragene."""
        rufer = rufende_app(konto)
        if rufer is None:
            return ALLE
        app = rufer.strip().lower()
        eintraege = {a.strip().lower() for a in self.einstellungen.private_stimmen_fuer}
        if app in eintraege and app != "medienpool":
            return ALLE
        return frozenset(e.split(":", 1)[1] for e in eintraege if e.startswith(f"{app}:"))

    def darf_privat(self, konto: Konto | None, stimme_id: UUID | str) -> bool:
        """Ob der Aufrufer diese private Stimme nutzen darf."""
        freigabe = self.private_freigabe(konto)
        return freigabe is ALLE or str(stimme_id).lower() in freigabe

    async def stimme_pruefen(self, wahl: StimmWahl, konto: Konto | None) -> Stimme | None:
        """Die Klonstimme einer Wahl (None beim Katalog); private nur, wenn der Aufrufer sie nutzen darf."""
        if wahl.art == "katalog":
            return None
        s = await self.stimmen.lesen(wahl.knoten_id)
        if s.bereich == "privat" and not self.darf_privat(konto, s.id):
            raise KeinRechtAufStimme("Private Stimmen sind dieser App nicht erlaubt")
        return s

    async def gewaehlt(self, wahl: StimmWahl) -> Gewaehlt:
        """Für das Werk: Katalogname oder die Referenz der Klonstimme als Datei samt Referenztext. Fehlt der Text (etwa
        bei übernommenen Stimmen), wird er einmal herausgehört und in den Angaben gespeichert: das Modell klont nur mit
        einem Text, der genau zur Referenz passt, sauber."""
        if wahl.art == "katalog":
            return Katalogstimme(wahl.name or self.einstellungen.stimme_vorgabe)
        datei, text = await self.stimmen.referenz(wahl.knoten_id)
        s = await self.stimmen.lesen(wahl.knoten_id)
        sprache = s.angaben.sprache if s.angaben else "de"
        if not text.strip() and self.geruest.leitstelle is not None:
            text = await self.hoeren_text(datei, sprache)
            if text and s.angaben:
                await self.stimmen.aendern(wahl.knoten_id, s.angaben.model_copy(update={"referenztext": text[:2000]}))
        return Klonstimme(referenz=datei, referenztext=text, sprache=sprache)

    async def tempo_schluessel(self, rolle, sprache: str) -> str:
        """Unter welchem Schlüssel das Sprechtempo einer Rolle gemessen wird: die Stimme, bei einer Klonstimme im
        Abdruckmodus mit Zusatz (sie spricht dann anders schnell als mit Referenztext)."""
        if rolle.stimme.art != "klon":
            return rolle.stimme.schluessel
        s = await self.stimmen.lesen(rolle.stimme.knoten_id)
        probe = Klonstimme(referenz=Path("-"), referenztext=(s.angaben.referenztext if s.angaben else ""),
                           sprache=s.angaben.sprache if s.angaben else "de")
        modus = mit_modus(probe, rolle.klonmodus, sprache, self.einstellungen.klonen_sprachfremd).modus
        return rolle.stimme.schluessel + ("|abdruck" if modus == "abdruck" else "")

    async def hoeren_text(self, datei: Path, sprache: str) -> str:
        """Was in einer Aufnahme gesprochen wird (Hördienst über die Leitstelle)."""
        return (await self._hoeren(datei, sprache)).text

    async def hoeren_woerter(self, datei: Path, sprache: str) -> list[WortZeit]:
        """Die Wörter einer Aufnahme mit Zeiten und Sicherheit (zum Zuschneiden einer Probe)."""
        gehoert = await self._hoeren(datei, sprache)
        return [WortZeit(w.wort, w.start, w.ende) for s in gehoert.segmente for w in s.woerter]

    async def _hoeren(self, datei: Path, sprache: str):
        ls = self.geruest.leitstelle
        if ls is None:
            raise KeineLeitstelle("Zum Hören braucht die Vertonung die Leitstelle")
        return await hoeren(ls, self.einstellungen.dienst_hoeren, datei, sprache, titel="Vertonung: hören")

    async def stimmen_namen(self, wahlen: list[StimmWahl]) -> dict[str, str]:
        namen: dict[str, str] = {}
        for w in wahlen:
            if w.art == "katalog":
                namen[w.schluessel] = w.name or VORGABE
            else:
                try:
                    namen[w.schluessel] = (await self.stimmen.lesen(w.knoten_id)).name
                except Exception:  # noqa: BLE001 - gelöschte Stimme: der Plan bleibt lesbar
                    namen[w.schluessel] = "Stimme fehlt"
        return namen
