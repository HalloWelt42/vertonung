"""Was eine Herkunft von Vertonungen können muss."""

from __future__ import annotations

from typing import Protocol

from ..zeitachse import Zeitachse
from .modell import Auswahl, Geaendert, NeuVertonen, QuelleStand, Vertonung


class Quelle(Protocol):
    kennung: str
    titel: str

    async def eingerichtet(self) -> bool: ...

    async def alle(self) -> tuple[list[Vertonung], QuelleStand]: ...

    async def eine(self, kennung: str) -> Vertonung | None: ...

    async def erledigen(self, kennungen: list[str], erledigt: bool) -> list[str]:
        """Abhaken oder zurücknehmen; zurück kommt, was sich änderte."""

    async def loeschen(self, kennungen: list[str]) -> Geaendert:
        """Nach Zustand: Wartendes nur aus der Warteliste, sonst alles, was dazugehört. Laufendes bleibt."""

    async def abbrechen(self, kennung: str) -> None: ...

    async def erneut(self, kennung: str) -> None:
        """Einen gescheiterten oder abgebrochenen Lauf wieder einreihen; Fertiges gilt weiter."""

    async def neu_vertonen(self, kennung: str, wunsch: NeuVertonen) -> None: ...

    async def auswahl(self, kennung: str) -> Auswahl: ...

    async def spur_loeschen(self, kennung: str, spur: str) -> None: ...

    async def spur_als_standard(self, kennung: str, spur: str) -> None: ...

    async def zeitachse(self, kennung: str) -> Zeitachse | None: ...

    async def anhalten(self, angehalten: bool) -> None: ...


class NichtMoeglich(Exception):
    """Diese Herkunft kann das nicht, oder die Vertonung ist gerade nicht in dem Zustand dafür."""


class GibtEsNicht(Exception):
    """Diese Vertonung gibt es nicht (mehr)."""
