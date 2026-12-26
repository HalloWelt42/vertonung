"""Die fachlichen Teile der Transkription, einmal verdrahtet: Ablage, Index, Vorschläge, Dienste, Ton. Aufträge und
Schnittstelle bekommen dieses eine Objekt statt vieler einzelner Abhängigkeiten."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from pathlib import Path
from uuid import UUID

from appkern.app import Begleiter, Geruest

from .ablage import orte
from .ablage.profile import Sprecherprofile
from .ablage.woerterbuch import Fachwoerter
from appkern.kellerwolke import Kellerwolke, KellerwolkeFehler, Knoten
from appkern.leitstelle import LeitstellenFehler

from .ablage.transkripte import Transkripte, zugang
from .abgleich import Abgleich
from .dienste import Klangwerk, KeinSprachmodell
from .einstellungen import TranskriptionsEinstellungen
from .mitlesen import Mitlesen
from .notizen import Notizen
from .sprachen import Sprachen
from .modell.transkript import Transkript
from .modell.woerterbuch import hinweis
from .sprechererkennung import Schwellen
from .stuecke import Stuecke
from .suchindex import Suchindex
from appkern.ton import Abspielfassungen, TonDienst, TonFehler
from .vorschlaege import Vorschlaege

log = logging.getLogger("vertonung")


class Teile(Begleiter):
    def __init__(self, geruest: Geruest[TranskriptionsEinstellungen], ausgenommen: tuple[str, ...] = ()) -> None:
        """`ausgenommen`: Ordner im Zweig, die nicht ins Verzeichnis gehören (siehe `Transkripte`)."""
        self.geruest = geruest
        self._nebenbei: set[asyncio.Task] = set()
        self.transkripte = Transkripte(lambda: geruest.kellerwolke, ausgenommen)
        self.profile = Sprecherprofile(lambda: geruest.kellerwolke)
        self.woerterbuch = Fachwoerter(lambda: geruest.kellerwolke)
        self.index = Suchindex(geruest.db)
        self.vorschlaege = Vorschlaege(geruest.db)
        self.notizen = Notizen(geruest.db, self.index)
        self.stuecke = Stuecke(self)
        self.abgleich = Abgleich(geruest, self.transkripte, self.index, self.notizen)
        e = lambda: geruest.einstellungen.stand  # noqa: E731
        self.mitlesen = Mitlesen(geruest.db, lambda: e().dienst_hoeren)
        self.ton = TonDienst(lambda: geruest.leitstelle, lambda: e().dienst_ton)     # Tonarbeit nur auf dem Mac
        self.sprachen = Sprachen(lambda: geruest.leitstelle, lambda: e().dienst_hoeren, lambda: e().hoer_sprache)
        self.abspielen = Abspielfassungen(geruest.daten / "abspielen", lambda: self.ton,
                                          lambda: float(self.einstellungen.abspiel_speicher_gb))
        self.klangwerk = Klangwerk(lambda: geruest.leitstelle,
                                   lambda: (e().dienst_hoeren, e().dienst_sprecher, e().dienst_trennen))
        self.angebote()

    async def hoer_hinweis(self) -> str:
        """Der Hinweis an den Hördienst: Stilsatz aus den Einstellungen und die Wörter des Fachwörter-Wörterbuchs."""
        wb, _ = await self.woerterbuch.lesen()
        return hinweis(self.einstellungen.hoer_stil, wb.woerter)

    def zugang(self, anfrage: UUID | None = None) -> Kellerwolke:
        """Der Zugang zur Kellerwolke; mit einer Anfrage (Datei außerhalb der App, aus der Kellerwolke angefragt) der
        Zugang mit ihrem Recht: genau diese Datei und ihre Begleiter, solange die Anfrage offen ist."""
        kw = zugang(lambda: self.geruest.kellerwolke)
        return kw.mit_anfrage(anfrage) if anfrage else kw

    async def dauer_merken(self, quelle: Knoten) -> None:
        """Die Dauer steht an der Aufnahme (Liste der Notizen), gelesen aus der Abspielfassung; der Kopf einer Aufnahme
        aus dem Browser nennt sie nicht. Ohne Tondienst kommt sie beim nächsten Öffnen."""
        if quelle.felder.get(orte.FELD_DAUER) is not None:
            return
        try:
            dauer = await self.ton.dauer(await self.abspielen.holen(quelle, self.zugang()), titel="Dauer", prioritaet="hintergrund")
            await self.zugang().felder_setzen(quelle.id, {orte.FELD_DAUER: round(dauer, 1)})
        except (KellerwolkeFehler, LeitstellenFehler, TonFehler) as f:
            log.info("Dauer von %s noch offen: %s", quelle.name, f)

    def nebenbei(self, arbeit: Coroutine) -> None:
        """Kleine Arbeit nach der Antwort, ohne Auftrag; beim Beenden der App darf sie verloren gehen."""
        lauf = asyncio.create_task(arbeit)
        self._nebenbei.add(lauf)
        lauf.add_done_callback(self._nebenbei.discard)

    def transkripte_fuer(self, anfrage: UUID | None = None) -> Transkripte:
        return self.transkripte.fuer(self.zugang(anfrage)) if anfrage else self.transkripte

    async def geschrieben(self, t: Transkript, knoten: Knoten, anfrage: UUID | None = None) -> None:
        """Nach jedem Schreiben eines Transkripts: der Baum der Aufnahmen steht im Verzeichnis (Liste, Suche); von
        Dateien anderswo (aus der Kellerwolke angefragt, von anderen Apps zum Vertonen geschickt) bleibt nur die Notiz
        zur Version."""
        if anfrage is None and await self.transkripte.im_verzeichnis(knoten):
            await self.index.eintragen(t, knoten)
        else:
            await self.index.notiz_merken(t, knoten)

    @property
    def einstellungen(self) -> TranskriptionsEinstellungen:
        return self.geruest.einstellungen.stand

    def ki_modell(self) -> str:
        """Das gewählte Sprachmodell für Korrektur und Auswertung; ohne Wahl ein klarer Fehler statt der Leitstelle."""
        if not (modell := self.einstellungen.ki_modell.strip()):
            raise KeinSprachmodell()
        return modell

    @property
    def schwellen(self) -> Schwellen:
        e = self.einstellungen
        return Schwellen(gruppieren=e.sprecher_zusammenlegen / 100, zusammenlegen=e.sprecher_zusammenlegen / 100,
                         sicher=e.sprecher_sicher / 100, vorschlag=e.sprecher_vorschlag / 100)

    @property
    def arbeit(self) -> Path:
        """Ordner für Zwischendateien der Aufträge (je Auftrag ein Unterordner, danach gelöscht)."""
        return self.geruest.daten / "arbeit"

    def angebote(self) -> None:
        """Auswahl aus dem System für die Einstellungen: Dienste und Modelle der Leitstelle."""
        g = self.geruest
        g.einstellungen.anbieten("hoer_sprache", self.sprachen.angebot)
        g.einstellungen.anbieten("dienst_sprecher", g.leitstelle_angebot("sprecher_erkennen"))
        g.einstellungen.anbieten("dienst_trennen", g.leitstelle_angebot("sprecher_trennen"))
        g.einstellungen.anbieten("ki_modell", g.leitstelle_angebot("text"))

    async def transkript_wegraeumen(self, transkript_id: UUID | str, wer: str, anfrage: UUID | None = None) -> None:
        """In den Papierkorb der Kellerwolke, aus Verzeichnis und Vorschlägen, mit Eintrag im Protokoll."""
        eintrag = await self.index.eintrag(transkript_id)
        await self.transkripte_fuer(anfrage).loeschen(transkript_id)
        await self.index.entfernen(transkript_id)
        await self.notizen.entfernen(transkript_id)
        await self.vorschlaege.entfernen(transkript_id)
        await self.geruest.protokoll.eintragen("transkript.geloescht", f"{eintrag.name if eintrag else transkript_id} in den Papierkorb",
                                               bezug_art="transkript", bezug_name=wer)

    async def starten(self) -> None:
        await self.index.einrichten()
        await self.notizen.einrichten()
        await self.vorschlaege.einrichten()
