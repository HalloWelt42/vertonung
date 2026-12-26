"""Eine laufende Aufnahme in Stücken annehmen (HELF-719). Ablauf am Gerät: melden, Stücke ab 0 schicken, zwischendurch
wieder melden (Lebenszeichen, auch in der Pause), am Ende abschließen. Jeder Schritt darf wiederholt werden."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from appkern.anmeldung import Konto

from ..stuecke import KENNUNG, Beschaeftigt, KeinPlatz, Kopf, Unbekannt, Unvollstaendig
from ..teile import Teile
from .gemeinsam import von

STUECK_MAX = 32 * 1024 * 1024
Kennung = Annotated[str, Path(pattern=KENNUNG)]
Nummer = Annotated[int, Path(ge=0, le=999_999)]


class Angekommen(BaseModel):
    lueckenlos: int = Field(description="so viele Stücke sind von vorn an ohne Lücke da")
    aufnahme_id: UUID | None = Field(None, description="nach einem Abriss hat der Server schon eine Notiz daraus gemacht")
    endgueltig: bool = False


class Abschluss(BaseModel):
    anzahl: int = Field(ge=0, le=999_999, description="so viele Stücke hat die Aufnahme")
    kopf: Kopf


class Abgeschlossen(BaseModel):
    aufnahme_id: UUID | None = Field(description="None: die Aufnahme war leer")


def router(teile: Teile) -> APIRouter:
    r = APIRouter(prefix="/api/v1/aufnahmen/laufend", tags=["Aufnahmen"])
    g = teile.geruest

    @r.put("/{kennung}", response_model=Angekommen)
    async def melden(kennung: Kennung, kopf: Kopf, konto: Konto = g.pflicht) -> Angekommen:
        n, e = await teile.stuecke.melden(kennung, kopf, von(konto))
        return Angekommen(lueckenlos=n, aufnahme_id=e.aufnahme_id if e else None, endgueltig=bool(e and e.endgueltig))

    @r.put("/{kennung}/stuecke/{nr}", status_code=204)
    async def stueck(kennung: Kennung, nr: Nummer, request: Request, konto: Konto = g.pflicht) -> None:
        """Körper ist das Stück, roh. Kommt es nur halb an, gilt es nicht."""
        daten = bytearray()
        async for teil in request.stream():
            daten += teil
            if len(daten) > STUECK_MAX:
                raise HTTPException(413, "Stück zu groß")
        try:
            await teile.stuecke.annehmen(kennung, nr, bytes(daten))
        except Unbekannt:
            raise HTTPException(404, "Diese Aufnahme kennt der Server nicht") from None
        except KeinPlatz as f:
            raise HTTPException(507, str(f)) from None

    @r.post("/{kennung}/abschliessen", response_model=Abgeschlossen, responses={409: {"description": "Es fehlen Stücke"}})
    async def abschliessen(kennung: Kennung, e: Abschluss, konto: Konto = g.pflicht) -> Abgeschlossen | JSONResponse:
        try:
            await teile.stuecke.melden(kennung, e.kopf, von(konto))
            ergebnis = await teile.stuecke.abschliessen(kennung, e.anzahl)
        except Unvollstaendig as f:
            return JSONResponse({"detail": str(f), "fehlend": f.fehlend}, status_code=409)
        except Beschaeftigt as f:
            raise HTTPException(503, str(f)) from None
        return Abgeschlossen(aufnahme_id=ergebnis.aufnahme_id if ergebnis else None)

    @r.delete("/{kennung}", status_code=204)
    async def verwerfen(kennung: Kennung, konto: Konto = g.pflicht) -> None:
        try:
            await teile.stuecke.verwerfen(kennung)
        except Beschaeftigt as f:
            raise HTTPException(503, str(f)) from None

    return r
