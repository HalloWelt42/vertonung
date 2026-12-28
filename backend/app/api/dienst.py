"""Vertonung als Dienst für andere Apps (App-Schlüssel der Kellerwolke): eine Aufnahme hochladen, auf Wunsch mit
Segmenten (Start, Ende, Text, Sprecher), Sprachen und Stimme; zurück kommt der Auftrag. Sein Ergebnis nennt den Plan;
der Ton liegt dann unter /api/v1/inhalt/plaene/<plan>/ergebnis (zeitgenau, so lang wie die Aufnahme), die Texte unter
`GET /dienst/<auftrag>/texte` (das Transkript schon, sobald es da ist). Ob Aufnahme, Plan und Ergebnis in der Kellerwolke bleiben, bestimmt der Sender
(`behalten`); ohne meldet er nach dem Herunterladen `POST /dienst/<auftrag>/abgeholt`, spätestens nach der Frist räumt
die Vertonung selbst weg."""

from __future__ import annotations

import json
import shutil
import uuid
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, TypeAdapter, ValidationError

from appkern.anmeldung import Konto
from appkern.app import von
from appkern.auftraege import Auftrag, FalscherZustand

from ..dienst import DienstEingabe, DienstSegment, Texte, ablegen, texte
from ..modell.plan import Klonmodus, StimmWahl
from ..dienstablage import Ablage
from ..teile import Teile, rufende_app
from ..zeitachse import Zeitachse

SEGMENTE = TypeAdapter(list[DienstSegment])


def fremd(konto: Konto, a: Ablage) -> bool:
    """Ein Dienstauftrag gehört der App, die ihn gab, auch wenn sie im Auftrag eines Menschen kam; nur die eigene
    Oberfläche sieht alle (HELF-78)."""
    app = rufende_app(konto)
    return app is not None and app != a.app


def bekannt_oder(z: Zeitachse, bekannt: str) -> Zeitachse | Response:
    return Response(status_code=304) if z.revision == bekannt else z


class Abgeholt(BaseModel):
    behalten: bool                  # true: bleibt in der Kellerwolke; false: liegt jetzt im Papierkorb


def router(teile: Teile) -> APIRouter:
    g = teile.geruest
    r = APIRouter(prefix="/api/v1", tags=["dienst"], dependencies=[g.pflicht])

    @r.post("/dienst/vertonen", response_model=Auftrag, status_code=201)
    async def vertonen(datei: UploadFile = File(...), name: str = Form(..., max_length=200),
                       sprache: str = Form("de"), ausgangssprache: str | None = Form(None),
                       stimme: str | None = Form(None, description='JSON wie {"art": "katalog", "name": "<Name aus dem Katalog>"} '
                                                                      'oder {"art": "klon", "knoten_id": "..."}; ohne: die Standardstimme'),
                       segmente: str | None = Form(None, description="JSON-Liste mit start, ende, text, sprecher"),
                       format: Literal["wie_quelle", "m4a"] = Form("m4a"),
                       stimmen: Literal["fest", "original"] = Form("fest", description="original: je Sprecher seine Stimme "
                                                                   "aus dem Video (wiederverwendet oder gewonnen), `stimme` "
                                                                   "als Ersatz; dann transkribiert die Vertonung selbst"),
                       klonmodus: Klonmodus = Form("auto", description="icl (mit Referenztext), abdruck (nur Stimmabdruck) "
                                                                    "oder auto (nach Sprache der Stimme)"),
                       behalten: bool = Form(True, description="false: nach dem Abholen in den Papierkorb, spätestens "
                                                               "48 Stunden nach dem Hochladen"),
                       hintergrund: bool | None = Form(None, description="Musik und Geräusche des Originals behalten; ohne: "
                                                                         "wie hier eingestellt"),
                       bezug: str | None = Form(None, max_length=200, description="Kennung beim Sender, etwa die des Videos"),
                       konto: Konto = g.pflicht) -> Auftrag:
        app = rufende_app(konto) or "Direkt"            # Ordner und Besitzer des Auftrags
        try:
            wahl = StimmWahl.model_validate_json(stimme) if stimme else None
            # Originalstimmen brauchen Sprecher und Wortzeiten; mitgeschickte Segmente haben beides nicht
            stuecke = SEGMENTE.validate_json(segmente) if segmente and stimmen == "fest" else None
        except (ValidationError, json.JSONDecodeError) as f:
            raise HTTPException(422, f"Stimme oder Segmente nicht lesbar: {f}") from f
        if wahl is not None:
            await teile.stimme_pruefen(wahl, konto)
        endung = ("." + datei.filename.rsplit(".", 1)[1].lower()) if datei.filename and "." in datei.filename else ".wav"
        ordner = teile.arbeit / f"dienst-{uuid.uuid4().hex}"
        ordner.mkdir(parents=True, exist_ok=True)
        try:
            roh = ordner / f"aufnahme{endung}"
            with open(roh, "wb") as ziel:
                while stueck := await datei.read(1024 * 1024):
                    ziel.write(stueck)
            haupt = await ablegen(teile, app, name, endung, roh, stuecke, ausgangssprache)
        finally:
            shutil.rmtree(ordner, ignore_errors=True)
        eingabe = DienstEingabe(haupt_id=haupt.id, name=name, ausgangssprache=ausgangssprache, sprache=sprache, stimme=wahl,
                                stimmen=stimmen, klonmodus=klonmodus, format=format, hintergrund=hintergrund, von=von(konto))
        auftrag = await g.auftraege.einreihen("dienst_vertonen", eingabe, titel=f"{name} ({app})")
        await teile.dienstablage.eintragen(auftrag.id, haupt.id, app, behalten, bezug)
        return auftrag

    @r.get("/dienst/{auftrag_id}/texte", response_model=Texte)
    async def texte_holen(auftrag_id: str, konto: Konto = g.pflicht) -> Texte:
        """Transkript der Quelle, sobald es vorliegt (wenn die Vertonung es transkribieren ließ, auch während der Auftrag
        läuft oder nachdem er scheiterte), und Text der neuen Tonspur mit Zeiten, wenn er fertig ist; vor `abgeholt` zu
        holen."""
        a = await teile.dienstablage.eine(auftrag_id)
        if a is None or fremd(konto, a):
            raise HTTPException(404, "Diesen Dienstauftrag gibt es nicht (mehr)")
        return await texte(teile, a, await g.auftraege.holen(auftrag_id))

    @r.get("/dienst/{auftrag_id}/zeitachse", response_model=Zeitachse)
    async def zeitachse_holen(auftrag_id: str, bekannt: str = "", konto: Konto = g.pflicht) -> Zeitachse | Response:
        """Zum Zusehen: Hüllkurven, Sprecher und Sätze mit ihrer Lage, sobald der Text feststeht (vorher 404). Kennt der
        Aufrufer die Revision schon (`bekannt`), kommt nur 304."""
        a = await teile.dienstablage.eine(auftrag_id)
        if a is None or fremd(konto, a):
            raise HTTPException(404, "Diesen Dienstauftrag gibt es nicht (mehr)")
        if a.plan_id is None:
            raise HTTPException(404, "Noch keine Zeitachse, der Text entsteht gerade")
        return bekannt_oder(await teile.zeitachse(a.plan_id), bekannt)

    @r.post("/dienst/{auftrag_id}/fortsetzen", response_model=Auftrag, status_code=201)
    async def fortsetzen(auftrag_id: str, konto: Konto = g.pflicht) -> Auftrag:
        """Einen gescheiterten, abgebrochenen oder unterbrochenen Dienstauftrag weiterführen statt die Aufnahme neu zu
        schicken: was schon transkribiert, übersetzt und gesprochen ist, bleibt. Zurück kommt der neue Auftrag; 404, wenn
        es den alten nicht mehr gibt (abgeholt oder Frist um), 409, wenn er noch läuft oder schon fertig ist."""
        a = await teile.dienstablage.eine(auftrag_id)
        if a is None or fremd(konto, a):
            raise HTTPException(404, "Diesen Dienstauftrag gibt es nicht (mehr)")
        try:
            return await teile.dienst_fortsetzen(a, von=von(konto))
        except FalscherZustand as f:
            raise HTTPException(409, str(f)) from f

    @r.post("/dienst/{auftrag_id}/abgeholt", response_model=Abgeholt)
    async def abgeholt(auftrag_id: str, konto: Konto = g.pflicht) -> Abgeholt:
        """Der Sender hat das Ergebnis; hat er beim Hochladen nicht behalten gewählt, geht jetzt alles in den Papierkorb."""
        a = await teile.dienstablage.eine(auftrag_id)
        if a is None or fremd(konto, a):
            raise HTTPException(404, "Diesen Dienstauftrag gibt es nicht (mehr)")
        if a.behalten:
            return Abgeholt(behalten=True)
        if (await g.auftraege.holen(auftrag_id)).zustand in ("wartet", "laeuft"):
            raise HTTPException(409, "Der Auftrag läuft noch")
        await teile.dienst_wegraeumen(a)
        return Abgeholt(behalten=False)

    return r
