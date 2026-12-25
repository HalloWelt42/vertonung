"""Notizen: Aufnahme und Text als eine Sache, für die Seite Notizen und für andere Apps (Klartext). Hochladen,
Fortsetzen, Löschen und Transkribieren laufen über die Wege der Aufnahmen (/aufnahmen, /transkribieren), der Text mit
Zeiten über /transkripte; hier stehen Liste, Ordner, Umbenennen und wo eine Notiz verwendet wird."""

from __future__ import annotations

from uuid import UUID

from appkern.anmeldung import Konto
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..ablage import orte
from ..modell.transkript import Aenderung
from ..notizen import MitText, Notiz, NotizenSeite, Verwendung, umziehen, verwendungen
from ..teile import Teile
from .gemeinsam import AuftragKurz, laufende, von


class NotizMitStand(Notiz):
    auftrag: AuftragKurz | None = Field(None, description="wird gerade transkribiert oder fortgesetzt")


class Liste(NotizenSeite):
    eintraege: list[NotizMitStand]


class OrdnerEingabe(BaseModel):
    ordner: str = Field(min_length=1, max_length=300)


class NotizAenderung(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=150)
    ordner: str | None = Field(None, max_length=300, description="leer: ohne Ordner; ein neuer entsteht")


class Seite(BaseModel):
    kennung: str = Field(max_length=200)
    titel: str = Field(max_length=200)
    adresse: str | None = Field(None, max_length=1000)


class VerwendungEingabe(BaseModel):
    seiten: list[Seite] = Field(max_length=200)


def router(teile: Teile) -> APIRouter:
    g = teile.geruest
    r = APIRouter(prefix="/api/v1/notizen", tags=["notizen"], dependencies=[g.pflicht])

    async def eine(knoten_id: UUID) -> NotizMitStand:
        notiz = await teile.notizen.eine(knoten_id)
        if notiz is None:                      # eben erst entstanden: der Abgleich war noch nicht dort
            kw = teile.zugang()
            await teile.notizen.eintragen(await kw.knoten(knoten_id), (await kw.ich()).zweig)
            notiz = await teile.notizen.eine(knoten_id)
        if notiz is None:
            raise HTTPException(404, "Diese Notiz gibt es nicht")
        return NotizMitStand(**notiz.model_dump(), auftrag=AuftragKurz.aus((await laufende(g.auftraege)).get(str(knoten_id))))

    @r.get("", response_model=Liste)
    async def liste(ordner: str | None = None, suche: str = "", text: MitText | None = None, sprache: str | None = None,
                    sprecher: list[str] = Query(default_factory=list), ab: int = Query(0, ge=0),
                    anzahl: int = Query(50, ge=1, le=200)) -> Liste:
        """Neueste zuerst; `ordner` weglassen: alle, leer: die ohne Ordner. `text`: nur ohne oder nur mit Text."""
        seite = await teile.notizen.seite(ordner=ordner, suche=suche.strip(), text=text, sprache=sprache or None,
                                          sprecher=sprecher, ab=ab, anzahl=anzahl)
        laufend = await laufende(g.auftraege)
        return Liste(gesamt=seite.gesamt, alle=seite.alle, ohne_text=seite.ohne_text, ordner=seite.ordner,
                     eintraege=[NotizMitStand(**e.model_dump(), auftrag=AuftragKurz.aus(laufend.get(str(e.id)))) for e in seite.eintraege])

    @r.post("/ordner", status_code=201)
    async def ordner_anlegen(e: OrdnerEingabe) -> dict[str, str]:
        name = orte.unterordner(e.ordner)
        if not name:
            raise HTTPException(422, "Dieser Name taugt nicht für einen Ordner")
        kw = teile.zugang()
        k = await kw.ordner(orte.ort((await teile.transkripte.ordner()).pfad, name))
        await teile.notizen.eintragen(k, (await kw.ich()).zweig)
        return {"ordner": name}

    @r.delete("/ordner", status_code=204)
    async def ordner_loeschen(ordner: str = Query(min_length=1, max_length=300)) -> None:
        """Nur ein leerer Ordner; in den Papierkorb der Kellerwolke."""
        kw = teile.zugang()
        k = await kw.pfad(orte.ort((await teile.transkripte.ordner()).pfad, orte.unterordner(ordner)))
        async for _ in kw.alle_kinder(k.id):
            raise HTTPException(409, f"In {ordner} liegt noch etwas")
        await kw.loeschen(k.id)
        await teile.notizen.entfernen(k.id)

    @r.get("/{knoten_id}", response_model=NotizMitStand)
    async def lesen(knoten_id: UUID) -> NotizMitStand:
        return await eine(knoten_id)

    @r.patch("/{knoten_id}", response_model=NotizMitStand)
    async def aendern(knoten_id: UUID, a: NotizAenderung, konto: Konto = g.pflicht) -> NotizMitStand:
        kw = teile.zugang()
        k = await kw.knoten(knoten_id)
        if orte.art_der_aufnahme(k) is None and not orte.ist_transkript(k):
            raise HTTPException(422, f"{k.name} ist keine Notiz")
        ordner = orte.unterordner(a.ordner) if a.ordner is not None else None
        k = await umziehen(kw, await teile.transkripte.ordner(), k, a.name, ordner)
        transkript = k if orte.ist_transkript(k) else await teile.transkripte.zur_quelle(k.id)
        if transkript is not None:
            t, stand = await teile.transkripte.lesen(transkript.id)
            if a.name and t.name != a.name:
                t, stand = await teile.transkripte.schreiben(transkript.id, t.model_copy(update={"name": a.name}), stand.etag,
                                                             Aenderung(was="umbenannt", wer=von(konto), app=konto.app))
            await teile.geschrieben(t, stand)
        await teile.notizen.eintragen(await kw.knoten(k.id), (await kw.ich()).zweig)
        return await eine(k.id)

    @r.put("/{knoten_id}/verwendung", response_model=list[Verwendung])
    async def verwenden(knoten_id: UUID, e: VerwendungEingabe, konto: Konto = g.pflicht) -> list[Verwendung]:
        """Eine andere App nennt alle ihre Seiten, in denen die Notiz steht (leer: keine mehr); die Angaben anderer Apps
        bleiben. Sie stehen an der Aufnahme und sind vor dem Löschen zu sehen."""
        if not konto.app:
            raise HTTPException(403, "Nur für andere Apps mit ihrem Schlüssel")
        kw = teile.zugang()
        alle = [v for v in verwendungen(await kw.knoten(knoten_id)) if v.app != konto.app]
        alle += [Verwendung(app=konto.app, **s.model_dump()) for s in e.seiten]
        k = await kw.felder_setzen(knoten_id, {orte.FELD_VERWENDET: [v.model_dump() for v in alle]})
        await teile.notizen.eintragen(k, (await kw.ich()).zweig)
        return alle

    return r
