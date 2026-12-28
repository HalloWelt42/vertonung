"""Vertonung als Dienst für andere Apps (vor allem TubeVault über ihren Nachvertoner): eine Aufnahme kommt mit Sprachen,
Stimme und auf Wunsch schon mit Segmenten; sie liegt danach in der Kellerwolke unter `Dienst/<App>` im Zweig der
Vertonung, Segmente als Transkript daneben. Ein Auftrag erledigt den Rest: fehlt der Text, lässt er die
Aufnahme transkribieren und wartet darauf; fehlen die Sprecher, lässt er sie erkennen, damit Abschnitte an
Sprecherwechseln enden (Einstellung "An Sprecherwechseln schneiden"); dann Plan zeitgenau (mit Übersetzung, wenn die Sprachen
abweichen), sprechen, Ergebnis neben die Aufnahme. `texte` bietet dem Sender an, was dabei an Text entsteht: das
Transkript der Quelle, sobald es da ist (wenn die Vertonung es transkribieren ließ), und nach dem Ende den Text der
neuen Tonspur an seinen Zeiten."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from appkern.auftraege import Auftrag, AuftragAbgebrochen, Kontext

from . import originalstimmen, planen
from .ablage import orte
from .dienstablage import Ablage
from .fassung import FASSUNG
from .geduld import Geduld
from .modell.plan import Klonmodus, Quelle, StimmWahl, Ziel
from .teile import Teile
from .transkription.arten import SprecherEingabe, TranskribierenEingabe
from .werk.zeitlage import spannen

TEXTROLLEN = ("transkript", "untertitel", "untertitel_vtt")
WARTEN_S = 3


class TranskriptionGescheitert(Exception):
    """Das Transkribieren der Aufnahme endete ohne Transkript."""


class DienstSegment(BaseModel):
    start: float = Field(ge=0)
    ende: float = Field(ge=0)
    text: str
    sprecher: str | None = None


class DienstEingabe(BaseModel):
    haupt_id: UUID
    name: str
    ausgangssprache: str | None = None
    sprache: str = "de"
    stimme: StimmWahl | None = None             # eine Stimme für alle Sprecher (ohne: die Standardstimme)
    stimmen: Literal["fest", "original"] = "fest"   # original: je Sprecher seine Stimme aus dem Video, `stimme` als Ersatz
    klonmodus: Klonmodus = "auto"               # für Messungen und Sonderfälle; auto entscheidet nach Sprache der Stimme
    format: Literal["wie_quelle", "m4a"] = "m4a"
    hintergrund: bool | None = None             # Musik und Geräusche behalten; None: wie eingestellt
    von: str | None = None


def transkript_aus_segmenten(name: str, haupt_id: UUID, pfad: str, segmente: list[DienstSegment], sprache: str | None,
                             app: str) -> bytes:
    """Ein Transkript im gemeinsamen Format (`transkript/1`), lesbar für alle Apps."""
    namen = list(dict.fromkeys(s.sprecher or "Sprecher" for s in segmente))
    kennung = {n: f"s{i + 1}" for i, n in enumerate(namen)}
    jetzt = datetime.now(UTC).isoformat()
    t = {"format": "transkript/1", "name": name, "quelle": {"knoten_id": str(haupt_id), "pfad": pfad},
         "sprache": sprache or "auto", "dauer_s": max((s.ende for s in segmente), default=0.0),
         "erstellt_am": jetzt, "geaendert_am": jetzt,
         "sprecher": [{"kennung": kennung[n], "name": n} for n in namen],
         "segmente": [{"start": s.start, "ende": max(s.ende, s.start), "sprecher": kennung[s.sprecher or "Sprecher"], "text": s.text}
                      for s in segmente if s.text.strip()],
         "erzeugt_mit": {"dienst": app, "app": FASSUNG}, "aenderung": {"was": f"von {app} mitgegeben", "app": app}}
    return json.dumps(t, ensure_ascii=False, indent=1).encode("utf-8")


async def transkribieren_lassen(teile: Teile, k: Kontext, eingabe: TranskribierenEingabe, name: str, takt_s: float = WARTEN_S) -> None:
    """Die Aufnahme als eigenen Auftrag transkribieren und auf ihn warten; seine Schritte stehen im wartenden Auftrag. Er
    wird gemerkt: Nach einem Neustart wartet der Auftrag auf denselben. Scheitert er, gilt seine Meldung; wird der
    wartende abgebrochen, endet auch er. Damit er immer einen Platz bekommt, laufen von den wartenden Arten weniger, als
    Aufträge zugleich laufen dürfen (`arten.DIENST_HOECHSTENS`)."""
    auftraege = teile.geruest.auftraege
    if not k.zwischenstand.get("transkription"):
        neu = await auftraege.einreihen("transkribieren", eingabe, titel=name)
        await k.merken(transkription=neu.id)
        await teile.dienstablage.transkription_merken(k.auftrag_id, neu.id)
    a = await _abwarten(teile, k, k.zwischenstand["transkription"], takt_s)
    if a.zustand != "fertig":
        await k.merken(transkription=None)       # Wiederholen beginnt das Transkribieren neu
        raise TranskriptionGescheitert(f"Transkribieren: {a.fehler or a.zustand}")


async def _abwarten(teile: Teile, k: Kontext, kennung: str, takt_s: float) -> Auftrag:
    """Bis der andere Auftrag endet; wird der wartende abgebrochen, endet auch er."""
    auftraege = teile.geruest.auftraege
    while (a := await auftraege.holen(kennung)).zustand in ("wartet", "laeuft"):
        try:
            await k.pruefen()
        except AuftragAbgebrochen:
            await auftraege.abbrechen(kennung)
            raise
        await k.fortschritt(None, a.schritt or "wartet", phase="transkribieren")
        await asyncio.sleep(takt_s)
    return a


def ohne_sprecher(transkript: dict) -> bool:
    """Weiß das Transkript nicht, wer wann spricht? (Mitgeschickte Texte nennen oft niemanden.)"""
    return len({s.get("sprecher") for s in transkript.get("segmente") or []}) < 2


async def sprecher_erkennen_lassen(teile: Teile, k: Kontext, transkript_id: UUID, name: str, von: str | None,
                                   takt_s: float = WARTEN_S) -> None:
    """Die Sprecher im mitgeschickten Text als eigenen Auftrag erkennen und auf ihn warten (einmal je Auftrag). Scheitert
    er, geht die Vertonung mit den Abschnitten weiter, wie sie kamen; das steht im Protokoll."""
    geruest = teile.geruest
    if not k.zwischenstand.get("sprecher"):
        neu = await geruest.auftraege.einreihen("sprecher_erkennen", SprecherEingabe(
            transkript_id=transkript_id, weg="trennung", trenndienst=teile.einstellungen.schneiden_dienst or None, von=von), titel=name)
        await k.merken(sprecher=neu.id)
    a = await _abwarten(teile, k, k.zwischenstand["sprecher"], takt_s)
    if a.zustand != "fertig":
        await geruest.protokoll.eintragen("dienst.ohne_sprecher", f"{name}: {a.fehler or a.zustand}", stufe="warnung",
                                          bezug_art="auftrag", bezug_name=name)


async def dienst_ausfuehren(teile: Teile, k: Kontext) -> dict:
    from .arten import plan_ausfuehren       # spät: arten bindet diesen Ablauf als Art ein

    e: DienstEingabe = k.eingabe
    if vorgaenger := (await teile.geruest.auftraege.holen(k.auftrag_id)).wiederholung_von:
        await teile.dienstablage.uebergeben(vorgaenger, k.auftrag_id)      # wiederholt über die Seite Aufträge
    kw = teile.zugang()
    plaene = teile.plaene
    await k.fortschritt(0.0, "Text suchen", phase="vorbereiten")
    haupt = await kw.knoten(e.haupt_id)
    text = next((b for b in await kw.begleiter(haupt.id) if b.rolle in TEXTROLLEN), None)
    schneiden = teile.einstellungen.sprecher_schneiden
    if text is None:
        eingabe = TranskribierenEingabe(quelle_id=haupt.id, name=e.name, sprache=e.ausgangssprache or "auto", von=e.von,
                                        # Originalstimmen brauchen Sprecher und Wortzeiten, der Schnitt die Sprecher
                                        sprecher="trennung" if e.stimmen == "original" or schneiden else None,
                                        trenndienst=teile.einstellungen.schneiden_dienst or None)
        await transkribieren_lassen(teile, k, eingabe, e.name)
        text = next((b for b in await kw.begleiter(haupt.id) if b.rolle in TEXTROLLEN), None)
        if text is None:
            raise TranskriptionGescheitert("Das Transkribieren endete ohne Transkript neben der Aufnahme")
    plan_id = k.zwischenstand.get("plan_id")
    if plan_id is None:
        inhalt = (await kw.lesen_ganz(text.id)).decode("utf-8", "replace")
        ausgang = e.ausgangssprache
        transkript = None
        if text.name.lower().endswith((".srt", ".vtt")):
            segmente = planen.segmente_aus_untertiteln(inhalt)
        else:
            transkript = json.loads(inhalt)
            if schneiden and not k.zwischenstand.get("transkription") and ohne_sprecher(transkript):
                await sprecher_erkennen_lassen(teile, k, text.id, e.name, e.von)
                transkript = json.loads((await kw.lesen_ganz(text.id)).decode("utf-8", "replace"))
            segmente = planen.segmente_aus_transkript(transkript)
            if ausgang is None and transkript.get("sprache") not in (None, "", "auto"):
                ausgang = transkript["sprache"]
        stimme = e.stimme or StimmWahl.fest(teile.einstellungen.stimme_vorgabe)
        je_sprecher: dict[str, StimmWahl] = {}
        if e.stimmen == "original" and transkript is not None:
            zuordnung = await originalstimmen.zuordnen(teile, transkript, haupt, e.name, ausgang or "en", stimme,
                                                       teile.arbeit / f"{k.auftrag_id}-stimmen", Geduld.fuer(k).ton(teile.ton))
            je_sprecher = {z.sprecher: z.wahl for z in zuordnung}
            await k.merken(stimmen={z.sprecher: z.weg for z in zuordnung})
        dauer = haupt.felder.get("dauer_s")
        plan = planen.aus_segmenten(e.name, segmente, je_sprecher, stimme, quelle=Quelle(knoten_id=haupt.id, pfad=haupt.pfad, etag=haupt.etag),
                                    quelle_dauer_s=float(dauer) if isinstance(dauer, (int, float)) else None, sprache=e.sprache,
                                    ziel=Ziel(format=e.format, hintergrund=e.hintergrund), ausgangssprache=ausgang)
        for rolle in plan.rollen:
            rolle.klonmodus = e.klonmodus
        knoten = await plaene.speichern(haupt.id, plan)
        await teile.verzeichnis.eintragen(plan, knoten.id, haupt.id, haupt.pfad,
                                          await teile.stimmen_namen([r.stimme for r in plan.rollen]))
        plan_id = str(knoten.id)
        await k.merken(plan_id=plan_id)
        await teile.dienstablage.plan_merken(k.auftrag_id, plan_id)
    ergebnis = await plan_ausfuehren(teile, k, UUID(plan_id), None)
    return {**ergebnis, "plan_id": plan_id, "stimmen": k.zwischenstand.get("stimmen", {})}


class TextSegment(BaseModel):
    start: float
    ende: float
    text: str
    sprecher: str | None = None


class TextSpur(BaseModel):
    sprache: str
    segmente: list[TextSegment]


class Texte(BaseModel):
    transkript: TextSpur | None = Field(None, description="Text der Quelle mit Sprechern, nur wenn die Vertonung ihn "
                                                          "transkribieren ließ (mitgeschickte Segmente kennt der Sender)")
    uebersetzung: TextSpur | None = Field(None, description="Text der neuen Tonspur, an den Zeiten, an denen er dort "
                                                            "gesprochen wird (bei gleicher Sprache der neu gesprochene)")
    vorab: TextSpur | None = Field(None, description="solange der Auftrag läuft: was schon übersetzt ist, an den Zeiten der "
                                                     "Aufnahme (zum Mitlesen; endgültig ist erst `uebersetzung`)")


async def texte(teile: Teile, a: Ablage, auftrag: Auftrag) -> Texte:
    """Was ein Dienstauftrag an Text hat, zu holen vor `abgeholt` (danach liegt alles im Papierkorb): das Transkript,
    sobald es neben der Aufnahme liegt (auch wenn der Auftrag danach scheitert), den Text der
    neuen Tonspur erst, wenn der Auftrag fertig ist (vorher stehen seine Zeiten nicht fest); bis dahin `vorab`, was schon
    übersetzt ist."""
    kw = teile.zugang()
    ergebnis = auftrag.ergebnis or {}
    transkript = None
    if a.transkription is not None:
        b = next((x for x in await kw.begleiter(a.haupt_id) if x.rolle == "transkript"), None)
        if b is not None:
            t = json.loads((await kw.lesen_ganz(b.id)).decode("utf-8", "replace"))
            transkript = TextSpur(sprache=(t.get("sprache") if t.get("sprache") not in (None, "", "auto") else None)
                                  or ergebnis.get("ausgangssprache") or auftrag.eingabe.get("ausgangssprache") or "",
                                  segmente=[TextSegment(start=x.start, ende=x.ende, text=x.text.strip(), sprecher=x.sprecher)
                                            for x in planen.segmente_aus_transkript(t) if x.text.strip()])
    uebersetzung = vorab = None
    if auftrag.zustand == "laeuft" and a.plan_id is not None:
        plan, _ = await teile.plaene.lesen(a.plan_id)
        fertig = [x for x in plan.abschnitte if x.original is not None and not x.uebersetzung_noetig(plan.sprache)
                  and x.start is not None and x.ende is not None and x.text.strip()]
        if fertig:
            vorab = TextSpur(sprache=plan.sprache, segmente=[
                TextSegment(start=x.start, ende=x.ende, text=x.text.strip(), sprecher=plan.rolle(x.rolle).name) for x in fertig])
    if auftrag.zustand == "fertig" and a.plan_id is not None:
        plan, _ = await teile.plaene.lesen(a.plan_id)
        lage = {s.nr: s for s in spannen(plan)}
        uebersetzung = TextSpur(sprache=plan.sprache, segmente=[
            TextSegment(start=lage[x.nr].von, ende=lage[x.nr].bis, text=x.text.strip(), sprecher=plan.rolle(x.rolle).name)
            for x in plan.abschnitte if x.nr in lage and x.text.strip()])
    return Texte(transkript=transkript, uebersetzung=uebersetzung, vorab=vorab)


async def ablegen(teile: Teile, app: str, name: str, endung: str, datei, segmente: list[DienstSegment] | None,
                  ausgangssprache: str | None):
    """Aufnahme (und Segmente als Transkript) nach Dienst/<App>/ im Zweig der Vertonung; liefert den Knoten."""
    kw = teile.zugang()
    zweig = (await kw.ich()).zweig
    ordner = await kw.ordner(orte.ort(zweig, orte.DIENST, orte.dateiname(app)))
    stamm = orte.dateiname(name)
    haupt = None
    for n in range(1, 100):
        versuch = stamm if n == 1 else f"{stamm} ({n})"
        if await kw.finden(f"{ordner.pfad}/{versuch}{endung}") is None:
            haupt = await kw.schreiben(f"{ordner.pfad}/{versuch}{endung}", datei, nur_neu=True)
            break
    if haupt is None:
        raise ValueError("Kein freier Name für die Aufnahme")
    if segmente:
        await kw.begleiter_schreiben(haupt.id, "transkript", ".transkript.json",
                                     transkript_aus_segmenten(name, haupt.id, haupt.pfad, segmente, ausgangssprache, app),
                                     nur_neu=True, inhaltstyp=orte.JSON)
    return haupt
