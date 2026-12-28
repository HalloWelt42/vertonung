"""Arten von Aufträgen der Vertonung.

vertonen    Einen Plan mit dem Werk ausführen: erst übersetzen, was sich im Original geändert hat (das große Sprachmodell
            über die Leitstelle, nach jedem Fenster gemerkt), dann sprechen (nur Geändertes), fügen, einmal ins Zielformat schreiben, das
            Ergebnis neben die Hauptdatei legen, den Plan mit Prüfsummen und Bericht zurückschreiben. Wurde der Plan
            während des Laufs geändert, bleiben die Änderungen; übernommen wird nur, was zu ihnen passt.
"""

from __future__ import annotations

import asyncio
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, Field

from appkern.anfragen import Angebot
from appkern.auftraege import Art, Kontext, Phase
from appkern.kellerwolke import Aktion, Kellerwolke, StandVeraltet
from appkern.ton import Gelegt, Tonarbeit, Tonformat

from .modell.plan import Ergebnis, Plan
from .sprechen import KeineLeitstelle
from .teile import Teile
from .dienst import DienstEingabe, dienst_ausfuehren
from . import aussprache, beschreiben, hintergrund, zeitachse
from .fassung import FASSUNG
from .tempo import Probe
from .uebersetzen import knapper_fassen, plan_uebersetzen, zu_lang
from .werk.werk import RATE, ziel_format
from .geduld import Geduld, GeduldigeLeitstelle

# Ein Dienstauftrag wartet auf das Transkribieren seiner Aufnahme, einen eigenen Auftrag: es laufen immer weniger
# Dienstaufträge als Aufträge zugleich, sonst warteten alle Plätze auf einen, der keinen mehr bekommt.
GLEICHZEITIG = 4
DIENST_HOECHSTENS = 2

STIMMFORMAT = Tonformat(rate=RATE, kanaele=1, kodierung="pcm_f32le")      # Stimme vor dem Mischen
KOPF_BYTES = 4 * 1024 * 1024      # zum Messen des Quellformats reicht meist der Anfang der Datei


class VertonenEingabe(BaseModel):
    plan_id: UUID
    anfrage_id: UUID | None = Field(None, description="Anfrage der Kellerwolke, wenn die Hauptdatei außerhalb der App liegt")
    von: str | None = None


async def quelle_messen(teile: Teile, kw: Kellerwolke, haupt_id: UUID, ordner: Path, ton: Tonarbeit) -> tuple[Tonformat, float]:
    """Rate, Kanäle und Dauer der Aufnahme: erst aus dem Anfang der Datei, sonst aus der ganzen."""
    knoten = await kw.knoten(haupt_id)
    kopf = ordner / f"quelle{Path(knoten.name).suffix.lower()}"
    with open(kopf, "wb") as datei:
        async for stueck in kw.lesen(haupt_id, start=0, ende=KOPF_BYTES - 1):
            datei.write(stueck)
    try:
        e = await ton.eigenschaften(kopf, titel=f"{knoten.name}, messen")
        if not (e.rate and e.kanaele) or (knoten.groesse or 0) > KOPF_BYTES and e.dauer_s <= 0:
            raise ValueError("Kopf reicht nicht")
    except Exception:  # noqa: BLE001 - etwa MP4 mit dem Inhaltsverzeichnis am Ende: dann die ganze Datei
        await kw.herunterladen(haupt_id, kopf)
        e = await ton.eigenschaften(kopf, titel=f"{knoten.name}, messen")
    dauer = knoten.felder.get("dauer_s") or e.dauer_s
    return Tonformat(rate=e.rate or 48000, kanaele=min(e.kanaele or 2, 8), kodierung="pcm_s16le"), float(dauer)


def frisch_gesprochen(vorher: Plan, gelaufen: Plan, schluessel: dict[str, str] | None = None) -> list[Probe]:
    """Messproben des Sprechtempos aus den Abschnitten, die dieser Lauf neu gesprochen hat (Dauer bei Tempo 1);
    `schluessel` je Rolle (Teile.tempo_schluessel), sonst die Stimme."""
    alt = {a.nr: a.gesprochen_als for a in vorher.abschnitte}
    aus = []
    for a in gelaufen.abschnitte:
        if a.dauer_s and a.gesprochen_als and a.gesprochen_als != alt.get(a.nr):
            rolle = gelaufen.rolle(a.rolle)
            aus.append(Probe((schluessel or {}).get(rolle.kennung, rolle.stimme.schluessel), gelaufen.sprache,
                             len(a.gesprochen(gelaufen.sprache)), a.dauer_s * rolle.tempo))
    return aus


def uebertragen(ziel: Plan, gelaufen: Plan) -> Plan:
    """Ergebnisse eines Laufs in einen inzwischen geänderten Plan: je Abschnitt nur, wenn Nummer und Prüfsumme passen."""
    fertig = {a.nr: a for a in gelaufen.abschnitte}
    for a in ziel.abschnitte:
        g = fertig.get(a.nr)
        if g is not None and g.gesprochen_als == a.soll(ziel.rolle(a.rolle), ziel.sprache):
            a.gesprochen_als, a.dauer_s, a.bericht = g.gesprochen_als, g.dauer_s, g.bericht
    ziel.ergebnis, ziel.quelle_dauer_s = gelaufen.ergebnis, gelaufen.quelle_dauer_s or ziel.quelle_dauer_s
    return ziel


async def hintergrund_unterlegen(teile: Teile, k: Kontext, kw: Kellerwolke, haupt_id: UUID, plan_id: UUID, name: str, ordner: Path,
                                 geduld: Geduld, ton: Tonarbeit, stimme: Path, ziel: Path, format: Tonformat,
                                 dauer_s: float | None) -> Gelegt | None:
    """Musik und Geräusche der Aufnahme unter die fertige Stimme. Fällt das Trennen aus, bleibt es bei der Stimme allein: die
    Vertonung wird fertig, der Ausfall steht im Protokoll."""
    einst = teile.einstellungen
    await k.fortschritt(0.92, "Musik und Geräusche übernehmen", phase="hintergrund")
    try:
        teil = await hintergrund.abtrennen(teile.geruest.leitstelle, kw, haupt_id, einst.dienst_hintergrund, teile.speicher(plan_id),
                                           ordner, geduld, titel=f"{name}, Stimme entfernen")
        if teil[0].hoerbar:
            await zeitachse.huelle_messen(ton, teil[1], teile.speicher(plan_id), "hintergrund", quelle=teil[0].quelle,
                                          dauer_s=dauer_s, titel=f"{name}, Hüllkurve")
    except hintergrund.AUSFALL as f:
        teil = None
        await teile.geruest.protokoll.eintragen("vertonen.ohne_hintergrund", f"{name}: {f.meldung}", stufe="warnung",
                                                bezug_art="auftrag", bezug_name=name)
        await k.fortschritt(0.95, "Musik und Geräusche fehlen: Dienst nicht verfügbar")
    return await hintergrund.unterlegen(ton, stimme, teil, ziel, format, einst, titel=f"{name}, mischen")


async def plan_ausfuehren(teile: Teile, k: Kontext, plan_id: UUID, anfrage_id: UUID | None) -> dict:
    """Einen Plan ausführen (Auftrag Vertonen und Dienst): übersetzen, sprechen, fügen, ablegen, Plan zurückschreiben."""
    plaene = teile.plaene_fuer(anfrage_id)
    kw = teile.zugang(anfrage_id)
    einst = teile.einstellungen
    ordner = teile.arbeit / k.auftrag_id
    ordner.mkdir(parents=True, exist_ok=True)
    geduld = Geduld.fuer(k)
    ton = geduld.ton(teile.ton)
    huelle: asyncio.Task | None = None          # die Hüllkurve der Aufnahme entsteht nebenher, zum Zusehen
    try:
        await k.fortschritt(0.0, "Vorbereiten", phase="vorbereiten")
        plan, knoten = await plaene.lesen(plan_id)
        haupt_id = knoten.haupt_id or (plan.quelle.knoten_id if plan.quelle else None)
        if haupt_id is None:
            raise ValueError("Der Plan gehört zu keiner Datei")
        ls = teile.geruest.leitstelle
        if plan.art == "zeitgenau":
            huelle = asyncio.create_task(zeitachse.original_messen(
                teile.ton, kw, haupt_id, teile.speicher(plan_id), ordner, plan.quelle_dauer_s, f"{plan.name}, Hüllkurve"))
        if plan.zu_uebersetzen():
            if ls is None:
                raise KeineLeitstelle("Zum Übersetzen braucht die Vertonung die Leitstelle")

            async def merken(p: Plan) -> None:
                nonlocal knoten
                p.geaendert_am = datetime.now(UTC)
                knoten = await plaene.schreiben(plan_id, p, knoten.etag or "")

            async def uebersetzt(anteil: float, text: str) -> None:
                await k.fortschritt(0.02 + 0.2 * anteil, text, phase="uebersetzen")

            je_s = {r.kennung: await teile.tempo.zeichen_je_s(await teile.tempo_schluessel(r, plan.sprache), plan.sprache) * r.tempo
                    for r in plan.rollen}
            neu = await plan_uebersetzen(plan, GeduldigeLeitstelle(ls, geduld), zeichen_je_s=je_s, komfort=einst.komfort,
                                         fortschritt=uebersetzt, pruefen=k.pruefen, merken=merken,
                                         modell=einst.uebersetzen_modell)
            await k.merken(uebersetzt=sorted(set(k.zwischenstand.get("uebersetzt", [])) | set(neu)))
        quelle: Tonformat | None = None
        if plan.art == "zeitgenau":
            quelle, dauer = await quelle_messen(teile, kw, haupt_id, ordner, ton)
            plan.quelle_dauer_s = plan.quelle_dauer_s or dauer
        format, endung = ziel_format(plan.art, plan.ziel.format, einst.mp3_bitrate, quelle)
        ziel = ordner / f"ergebnis{endung}"
        gewuenscht = einst.hintergrund_behalten if plan.ziel.hintergrund is None else plan.ziel.hintergrund
        behalten = plan.art == "zeitgenau" and gewuenscht and ls is not None
        # Mit Hintergrund entsteht zuerst die Stimme allein, verlustfrei; ins Zielformat geht es genau einmal, beim Mischen
        stimme = ordner / "stimme.wav" if behalten else ziel
        stimmformat = STIMMFORMAT if behalten else format

        async def sprechen(p: Plan, von: float, bis: float):
            async def fortschritt(anteil: float, text: str) -> None:
                await k.fortschritt(von + (bis - von) * anteil, text, phase="sprechen")

            g, gelegt = await teile.werk(geduld, await teile.sprechplaetze()).ausfuehren(p, stimme=teile.gewaehlt, speicher=teile.speicher(plan_id), ziel=stimme,
                                                      format=stimmformat, fortschritt=fortschritt, pruefen=k.pruefen,
                                                      komfort=einst.komfort, hoechstens=einst.hoechstens,
                                                      spaeter=einst.spaeter_hoechstens)
            schluessel = {r.kennung: await teile.tempo_schluessel(r, p.sprache) for r in p.rollen}
            await teile.tempo.messen(frisch_gesprochen(p, g, schluessel))
            return g, gelegt

        gelaufen, gelegt = await sprechen(plan, 0.22, 0.86)
        # Übersetztes, das hörbar gestaucht werden müsste: einmal knapper fassen, neu sprechen
        lang = zu_lang(gelaufen, set(k.zwischenstand.get("uebersetzt", [])), einst.komfort) if ls else []
        if lang:
            await k.fortschritt(0.86, f"Knapper fassen: {len(lang)} Abschnitte sind zu lang für ihre Zeit", phase="sprechen")
            knapper = await knapper_fassen(GeduldigeLeitstelle(ls, geduld), lang, gelaufen.ausgangssprache or "en", gelaufen.sprache,
                                           titel=f"Vertonung: {gelaufen.name} knapper fassen",
                                           modell=einst.uebersetzen_modell)
            for a in gelaufen.abschnitte:
                if a.nr in knapper:
                    a.text = knapper[a.nr]
            if knapper:
                gelaufen, gelegt = await sprechen(gelaufen, 0.88, 0.91)
        if einst.aussprache_pruefen and ls:
            await k.fortschritt(0.91, "Aussprache prüfen", phase="sprechen")
            await aussprache.pruefen(gelaufen, stimme, gelegt.datei.dauer_s, ordner / "aussprache", ton,
                                     lambda d, s: geduld(lambda: teile.hoeren_woerter(d, s), "Hören"))
        gemischt = await hintergrund_unterlegen(teile, k, kw, haupt_id, plan_id, gelaufen.name, ordner, geduld, ton, stimme, ziel,
                                                format, gelaufen.quelle_dauer_s) if behalten else None
        gelegt = gemischt or gelegt
        await k.fortschritt(0.97, "Ablegen", phase="ablegen")
        erg = await plaene.ergebnis_ablegen(haupt_id, ziel)
        dauer_s = round(gelegt.datei.dauer_s, 2)
        welle = gelegt.wellenform or []
        gelaufen.ergebnis = Ergebnis(knoten_id=erg.id, pfad=erg.pfad, dauer_s=dauer_s, erstellt_am=datetime.now(UTC),
                                     wellenform=welle)
        gelaufen.geaendert_am = datetime.now(UTC)
        for _ in range(3):
            try:
                neu_knoten = await plaene.schreiben(plan_id, gelaufen, knoten.etag or "")
                break
            except StandVeraltet:
                aktuell, knoten = await plaene.lesen(plan_id)      # inzwischen geändert: Änderungen behalten
                gelaufen = uebertragen(aktuell, gelaufen)
        else:
            raise StandVeraltet("Der Plan ändert sich laufend; das Ergebnis liegt neben der Datei")
        haupt = await kw.knoten(haupt_id)
        await teile.verzeichnis.eintragen(gelaufen, neu_knoten.id, haupt_id, haupt.pfad,
                                          await teile.stimmen_namen([r.stimme for r in gelaufen.rollen]), anfrage_id,
                                          groesse=erg.groesse)
        return {"ergebnis": str(erg.id), "pfad": erg.pfad, "dauer_s": dauer_s, "abschnitte": len(gelaufen.abschnitte),
                "ersatz": sum(1 for a in gelaufen.abschnitte if a.bericht and a.bericht.ersatz),
                "sprache": gelaufen.sprache, "ausgangssprache": gelaufen.ausgangssprache,
                "hintergrund": gemischt is not None, "fassung": FASSUNG}
    finally:
        if huelle is not None:
            huelle.cancel()
            await asyncio.gather(huelle, return_exceptions=True)
        shutil.rmtree(ordner, ignore_errors=True)



def arten(teile: Teile) -> list[Art]:
    async def vertonen(k: Kontext) -> dict:
        e: VertonenEingabe = k.eingabe
        return await plan_ausfuehren(teile, k, e.plan_id, e.anfrage_id)

    async def dienst_vertonen(k: Kontext) -> dict:
        return await dienst_ausfuehren(teile, k)

    phasen = [Phase(schluessel="vorbereiten", titel="Vorbereiten", symbol="box-open"),
              Phase(schluessel="uebersetzen", titel="Übersetzen", symbol="language"),
              Phase(schluessel="sprechen", titel="Sprechen", symbol="microphone"),
              Phase(schluessel="hintergrund", titel="Hintergrund", symbol="music"),
              Phase(schluessel="ablegen", titel="Ablegen", symbol="cloud-arrow-up")]
    dienstphasen = [phasen[0], Phase(schluessel="transkribieren", titel="Transkribieren", symbol="closed-captioning"), *phasen[1:]]
    return [
        Art("dienst_vertonen", "Vertonen für eine App", dienst_vertonen, eingabe=DienstEingabe, fortsetzbar=True,
            nach_neustart="fortsetzen", phasen=dienstphasen, hoechstens=DIENST_HOECHSTENS,
            beschreiben=beschreiben.dienst),
        Art("vertonen", "Vertonen", vertonen, eingabe=VertonenEingabe, fortsetzbar=True, nach_neustart="fortsetzen",
            phasen=phasen, beschreiben=beschreiben.vertonen),
    ]


# Was die App im Dateimenü der Kellerwolke anbietet (und in der eigenen Dateiwahl). Alle öffnen die Oberfläche: die
# Stimmen wählt der Mensch, bevor gesprochen wird (Vorschau vor Anwenden).
MEDIEN = ("audio/*", "video/*")
TEXTE = ("text/plain", "text/markdown")
ANGEBOTE = [
    Angebot(Aktion(kennung="oeffnen", titel="In Vertonung öffnen", symbol="fa-up-right-from-square", typen=MEDIEN + TEXTE,
                   art="oeffnen", rolle="vertonung")),
    Angebot(Aktion(kennung="vorlesen", titel="Vorlesen", titel_erneut="Neu vorlesen", symbol="fa-book-open-reader",
                   typen=TEXTE, art="oeffnen", rolle="sprache")),
    Angebot(Aktion(kennung="neu_sprechen", titel="Neu sprechen", titel_erneut="Erneut neu sprechen", symbol="fa-clock",
                   typen=MEDIEN, art="oeffnen", rolle="sprache")),
]
