"""Die Liste aller Vertonungen, eigene und die aus TubeVault (`app/vertonungen`): Zustände, Tonspuren, abhaken, löschen,
neu vertonen und die Zeitachse zum Zusehen."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from appkern.anmeldung import Konto

from ..teile import Teile
from ..vertonungen.modell import Auswahl, Geaendert, NeuVertonen, Seite, Vertonung, Zustand
from ..zeitachse import Zeitachse
from .dienst import bekannt_oder

HOECHSTENS = 500


class Erledigen(BaseModel):
    ids: list[str] | None = Field(None, description="ohne: alle neuen")
    erledigt: bool = True


class Auswahlliste(BaseModel):
    ids: list[str]


class Anhalten(BaseModel):
    angehalten: bool


def router(teile: Teile) -> APIRouter:
    g = teile.geruest
    r = APIRouter(prefix="/api/v1", tags=["vertonungen"])
    liste = teile.vertonungen

    @r.get("/vertonungen", response_model=Seite, dependencies=[g.pflicht])
    async def alle(zustand: Zustand | None = None, suche: str = "", ab: int = 0, anzahl: int = 100) -> Seite:
        return await liste.seite(zustand=zustand, suche=suche, ab=max(0, ab), anzahl=max(1, min(anzahl, HOECHSTENS)))

    @r.post("/vertonungen/erledigt", response_model=Geaendert)
    async def erledigen(a: Erledigen, konto: Konto = g.mensch) -> Geaendert:
        """Abhaken oder zurücknehmen; Tonspuren bleiben. Zurück kommt, was sich änderte (zum Rückgängigmachen)."""
        return Geaendert(ids=await liste.erledigen(a.ids, a.erledigt))

    @r.post("/vertonungen/loeschen", response_model=Geaendert)
    async def loeschen(a: Auswahlliste, konto: Konto = g.mensch) -> Geaendert:
        """Wartendes verlässt nur die Warteliste, sonst gehen alle Tonspuren. Videos und Aufnahmen bleiben, Laufendes auch."""
        return await liste.loeschen(a.ids)

    @r.post("/quellen/{kennung}/anhalten", status_code=204)
    async def anhalten(kennung: str, a: Anhalten, konto: Konto = g.mensch) -> Response:
        if kennung not in liste.quellen:
            raise HTTPException(404, "Diese Quelle gibt es nicht")
        await liste.quellen[kennung].anhalten(a.angehalten)
        return Response(status_code=204)

    @r.get("/vertonungen/{vertonung_id}", response_model=Vertonung, dependencies=[g.pflicht])
    async def eine(vertonung_id: str) -> Vertonung:
        return await liste.eine(vertonung_id)

    @r.get("/vertonungen/{vertonung_id}/auswahl", response_model=Auswahl, dependencies=[g.pflicht])
    async def auswahl(vertonung_id: str) -> Auswahl:
        quelle, kennung = liste.quelle(vertonung_id)
        return await quelle.auswahl(kennung)

    @r.post("/vertonungen/{vertonung_id}/neu", response_model=Vertonung)
    async def neu(vertonung_id: str, wunsch: NeuVertonen, konto: Konto = g.mensch) -> Vertonung:
        quelle, kennung = liste.quelle(vertonung_id)
        await quelle.neu_vertonen(kennung, wunsch)
        return await liste.eine(vertonung_id)

    @r.post("/vertonungen/{vertonung_id}/erneut", response_model=Vertonung)
    async def erneut(vertonung_id: str, konto: Konto = g.mensch) -> Vertonung:
        quelle, kennung = liste.quelle(vertonung_id)
        await quelle.erneut(kennung)
        return await liste.eine(vertonung_id)

    @r.post("/vertonungen/{vertonung_id}/abbrechen", status_code=204)
    async def abbrechen(vertonung_id: str, konto: Konto = g.mensch) -> Response:
        quelle, kennung = liste.quelle(vertonung_id)
        await quelle.abbrechen(kennung)
        return Response(status_code=204)

    @r.delete("/vertonungen/{vertonung_id}/spuren/{spur}", status_code=204)
    async def spur_loeschen(vertonung_id: str, spur: str, konto: Konto = g.mensch) -> Response:
        quelle, kennung = liste.quelle(vertonung_id)
        await quelle.spur_loeschen(kennung, spur)
        return Response(status_code=204)

    @r.post("/vertonungen/{vertonung_id}/spuren/{spur}/standard", response_model=Vertonung)
    async def spur_als_standard(vertonung_id: str, spur: str, konto: Konto = g.mensch) -> Vertonung:
        quelle, kennung = liste.quelle(vertonung_id)
        await quelle.spur_als_standard(kennung, spur)
        return await liste.eine(vertonung_id)

    @r.get("/vertonungen/{vertonung_id}/zeitachse", response_model=Zeitachse | None, dependencies=[g.pflicht])
    async def zeitachse(vertonung_id: str, bekannt: str = "") -> Zeitachse | None | Response:
        """null, solange es keine gibt (der Text entsteht noch)."""
        quelle, kennung = liste.quelle(vertonung_id)
        z = await quelle.zeitachse(kennung)
        return bekannt_oder(z, bekannt) if z else None

    # Bild und Ton aus TubeVault: der Browser braucht so nur die Anmeldung hier

    async def reichen(pfad: str, request: Request) -> Response:
        antwort = await teile.tubevault.inhalt(pfad, {k: v for k in ("range", "if-none-match", "if-range") if (v := request.headers.get(k))})
        kopf = {k: v for k in ("content-type", "content-length", "content-range", "accept-ranges", "etag", "last-modified", "cache-control")
                if (v := antwort.headers.get(k))}
        return StreamingResponse(antwort.aiter_raw(), status_code=antwort.status_code, headers=kopf, background=BackgroundTask(antwort.aclose))

    @r.get("/inhalt/videos/{video_id}/bild")
    async def bild(video_id: str, request: Request, konto: Konto = g.lesen) -> Response:
        return await reichen(f"/api/player/{video_id}/thumbnail", request)

    @r.get("/inhalt/videos/{video_id}/film")
    async def film(video_id: str, request: Request, konto: Konto = g.lesen) -> Response:
        return await reichen(f"/api/player/{video_id}", request)

    @r.get("/inhalt/videos/{video_id}/spuren/{spur}")
    async def spur(video_id: str, spur: int, request: Request, konto: Konto = g.lesen) -> Response:
        return await reichen(f"/api/player/{video_id}/track/{spur}", request)

    return r

