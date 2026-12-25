"""Abgleich des Suchindex mit den Transkripten im Zweig der App in der Kellerwolke (Begleiter des Gerüsts).

Beim Verbinden einmal vollständig (nur geänderte Dateien werden gelesen), danach über den Ereignisstrom der
Kellerwolke: neue, geänderte, verschobene und gelöschte Transkripte kommen von selbst in den Index, auch wenn sie
außerhalb der App geändert wurden (etwa eine Version in der Kellerwolke zurückgeholt). Reicht das Journal nicht mehr
zurück, gleicht er wieder vollständig ab. Fehler stehen im Log; nach einer Pause beginnt er neu.
"""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

from appkern.app import Begleiter, Geruest
from appkern.kellerwolke import Knoten, KellerwolkeFehler, NichtGefunden

from .ablage import orte
from .ablage.transkripte import KeineKellerwolke, Transkripte, Unlesbar
from .notizen import Notizen
from .suchindex import Suchindex

logger = logging.getLogger("transkription.abgleich")
PAUSE_S = 30.0


class Abgleich(Begleiter):
    def __init__(self, geruest: Geruest, transkripte: Transkripte, index: Suchindex, notizen: Notizen) -> None:
        self.geruest = geruest
        self.transkripte = transkripte
        self.index = index
        self.notizen = notizen
        self._aufgabe: asyncio.Task | None = None
        self.bereit = asyncio.Event()   # nach dem ersten vollständigen Abgleich (für Tests und die Anzeige)

    async def verbunden(self) -> None:
        await self.stoppen()
        self.bereit.clear()
        if self.geruest.kellerwolke is not None:
            self._aufgabe = asyncio.create_task(self._laufen(), name="abgleich")

    async def stoppen(self) -> None:
        if self._aufgabe is not None:
            self._aufgabe.cancel()
            await asyncio.gather(self._aufgabe, return_exceptions=True)
            self._aufgabe = None

    async def _laufen(self) -> None:
        while True:
            try:
                await self._folgen()
            except asyncio.CancelledError:
                raise
            except (KellerwolkeFehler, KeineKellerwolke) as f:
                logger.warning("Abgleich mit der Kellerwolke unterbrochen: %s", f)
            except Exception:  # noqa: BLE001 - der Abgleich darf die App nie anhalten
                logger.exception("Abgleich")
            await asyncio.sleep(PAUSE_S)

    async def _folgen(self) -> None:
        ordner = await self.transkripte.zweig()
        seit = await self.index.abgleich_seit(ordner.id)
        if seit == 0:
            seit = await self._journal_ende(ordner.id)      # erst die Stelle merken, dann lesen: nichts geht verloren
        # bei jedem Start einmal ganz: so heilt auch, was ohne eigenes Ereignis anders wurde (gelesen wird nur, was
        # sich in Stand oder Ort unterscheidet)
        await self.vollstaendig()
        await self.index.abgleich_merken(ordner.id, seit)
        self.bereit.set()
        async for stand in self.transkripte.kw.beobachten(ordner.id, seit):
            if stand.luecke:
                await self.vollstaendig()
            else:
                for knoten_id in dict.fromkeys(e.knoten_id for e in stand.eintraege):
                    await self.nachlesen(knoten_id, ordner)
            await self.index.abgleich_merken(ordner.id, stand.bis)

    async def _journal_ende(self, ordner_id: UUID) -> int:
        seit = 0
        while True:
            stand = await self.transkripte.kw.aenderungen(ordner_id, seit, 500)
            seit = stand.bis
            if len(stand.eintraege) < 500:
                return seit

    async def vollstaendig(self) -> None:
        """Alle Notizen und Transkripte; nur Transkripte mit anderem Stand oder Ort werden gelesen, Verschwundenes entfernt."""
        bekannt = await self.index.lagen()
        zweig = (await self.transkripte.zweig()).pfad
        gesehen: set[str] = set()
        async for k in self.transkripte.alle():
            gesehen.add(str(k.id))
            await self.notizen.eintragen(k, zweig)
            if orte.ist_transkript(k) and bekannt.get(str(k.id)) != (k.etag, k.pfad):
                await self._eintragen(k.id)
        for tid in set(bekannt) - gesehen:
            await self.index.entfernen(tid)
        for kennung in await self.notizen.bekannte() - gesehen:
            await self.notizen.entfernen(kennung)

    async def nachlesen(self, knoten_id: UUID, ordner: Knoten) -> None:
        """Eine geänderte Stelle: liegt dort (noch) ein Transkript irgendwo im Zweig der App, kommt es in den Index,
        sonst heraus. Ein umbenannter oder verschobener Ordner meldet nur sich selbst; seine Transkripte haben dann
        einen neuen Pfad (oder liegen nicht mehr im Zweig) und werden mit nachgelesen."""
        try:
            knoten = await self.transkripte.kw.knoten(knoten_id)
        except NichtGefunden:
            for tid in [knoten_id, *await self.notizen.entfernen(knoten_id)]:
                await self.index.entfernen(tid)
            return
        await self.notizen.eintragen(knoten, ordner.pfad)
        if knoten.ist_ordner:
            await self._ordner_nachlesen(knoten, ordner)
            return
        if not self.transkripte.gehoert_dazu(knoten.pfad, ordner.pfad) or not orte.ist_transkript(knoten):
            await self.index.entfernen(knoten_id)
            return
        if (await self.index.lagen()).get(str(knoten_id)) != (knoten.etag, knoten.pfad):
            await self._eintragen(knoten_id)

    async def _ordner_nachlesen(self, unter: Knoten, ordner: Knoten) -> None:
        bekannt = await self.index.lagen()
        offen = [unter.id]
        while offen:
            async for k in self.transkripte.kw.alle_kinder(offen.pop()):
                if k.ist_ordner:
                    offen.append(k.id)
                await self.notizen.eintragen(k, ordner.pfad)
                if not orte.ist_transkript(k):
                    continue
                if not self.transkripte.gehoert_dazu(k.pfad, ordner.pfad):
                    await self.index.entfernen(k.id)
                elif bekannt.get(str(k.id)) != (k.etag, k.pfad):
                    await self._eintragen(k.id)

    async def _eintragen(self, knoten_id: UUID) -> None:
        try:
            t, knoten = await self.transkripte.lesen(knoten_id)
        except NichtGefunden:
            await self.index.entfernen(knoten_id)
            return
        except Unlesbar as f:
            logger.warning("Transkript %s bleibt aus dem Index: %s", knoten_id, f)
            return
        await self.index.eintragen(t, knoten)
