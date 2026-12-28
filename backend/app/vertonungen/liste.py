"""Führt die Quellen zu einer Liste zusammen und verteilt jede Handlung an die, der die Vertonung gehört. Eine Kennung ist
`<Quelle>:<Kennung dort>`."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime

from .modell import ZUSTAENDE, Geaendert, Seite, Summe, Vertonung, Zustand
from .quelle import GibtEsNicht, Quelle

ANFANG = datetime.min.replace(tzinfo=UTC)


def _sortiert(eintraege: list[Vertonung]) -> list[Vertonung]:
    """Nach Abschnitten; was wartet, in der Reihenfolge des Drankommens, sonst das Neueste zuerst."""
    aus: list[Vertonung] = []
    for z in ZUSTAENDE:
        aus += sorted((e for e in eintraege if e.zustand == z), key=lambda e: (e.datum or ANFANG, e.id), reverse=z not in ("laeuft", "wartet"))
    return aus


def _passt(e: Vertonung, woerter: list[str]) -> bool:
    text = f"{e.name} {e.zusatz}".lower()
    return all(w in text for w in woerter)


class Vertonungen:
    def __init__(self, quellen: Sequence[Quelle]) -> None:
        self.quellen = {q.kennung: q for q in quellen}

    def quelle(self, vertonung_id: str) -> tuple[Quelle, str]:
        art, _, kennung = vertonung_id.partition(":")
        if art not in self.quellen or not kennung:
            raise GibtEsNicht("Diese Vertonung gibt es nicht")
        return self.quellen[art], kennung

    async def _eingerichtete(self) -> list[Quelle]:
        return [q for q in self.quellen.values() if await q.eingerichtet()]

    async def seite(self, *, zustand: Zustand | None = None, suche: str = "", ab: int = 0, anzahl: int = 100) -> Seite:
        antworten = await asyncio.gather(*(q.alle() for q in await self._eingerichtete()))
        woerter = suche.lower().split()
        gefunden = [e for eintraege, _ in antworten for e in eintraege if _passt(e, woerter)]
        summen = {z: Summe(anzahl=sum(e.zustand == z for e in gefunden), groesse=sum(e.groesse for e in gefunden if e.zustand == z))
                  for z in ZUSTAENDE}
        gewaehlt = _sortiert([e for e in gefunden if zustand is None or e.zustand == zustand])
        return Seite(eintraege=gewaehlt[ab:ab + anzahl], gesamt=len(gewaehlt), summen=summen, quellen=[s for _, s in antworten])

    async def eine(self, vertonung_id: str) -> Vertonung:
        quelle, kennung = self.quelle(vertonung_id)
        v = await quelle.eine(kennung)
        if v is None:
            raise GibtEsNicht("Diese Vertonung gibt es nicht mehr")
        return v

    async def _alle_im(self, zustand: Zustand) -> list[str]:
        return [e.id for q in await self._eingerichtete() for e in (await q.alle())[0] if e.zustand == zustand]

    def _je_quelle(self, ids: list[str]) -> dict[str, list[str]]:
        aus: dict[str, list[str]] = {}
        for i in ids:
            quelle, kennung = self.quelle(i)
            aus.setdefault(quelle.kennung, []).append(kennung)
        return aus

    async def erledigen(self, ids: list[str] | None, erledigt: bool) -> list[str]:
        """Ohne Auswahl alle neuen."""
        if ids is None:
            ids = await self._alle_im("neu" if erledigt else "erledigt")
        return [f"{q}:{k}" for q, kennungen in self._je_quelle(ids).items() for k in await self.quellen[q].erledigen(kennungen, erledigt)]

    async def loeschen(self, ids: list[str]) -> Geaendert:
        aus = Geaendert(ids=[])
        for q, kennungen in self._je_quelle(ids).items():
            g = await self.quellen[q].loeschen(kennungen)
            aus.ids += [f"{q}:{k}" for k in g.ids]
            aus.misslungen += [m.model_copy(update={"id": f"{q}:{m.id}"}) for m in g.misslungen]
        return aus
