"""Die Zeitachse einer Vertonung zum Zusehen (TV-26): Hüllkurven von Original, Hintergrund und neuer Stimme, wer wann
spricht und wie jeder Satz in seine Zeit passt.

Sie entsteht aus dem Plan und dem, was in seinem Zwischenspeicher liegt, also jederzeit neu und ohne eigenen Zustand: auch
nach einem Neustart und auch, wenn die Vertonung längst fertig ist. Die Hüllkurven misst der Tondienst auf dem Mac; fehlt
eine, fehlt nur ihre Bahn. `revision` ändert sich mit dem Inhalt, wer sie kennt, holt nichts doppelt."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from appkern.kellerwolke import Kellerwolke
from appkern.ton import Aufbereiten, Messen, Tonarbeit, wav

from .einstellungen import AppEinstellungen
from .modell.plan import Abschnitt, Plan
from .werk.werk import Fertiges, abschnitt_datei, beleg_datei
from .werk.zeitlage import Fenster, legen

log = logging.getLogger("vertonung.zeitachse")
PUNKTE_HOECHSTENS = 6000
PUNKTE_JE_S = 20
Bahn = Literal["original", "hintergrund"]


class Wechsel(BaseModel):
    """Wer in der Aufnahme wann spricht."""

    von: float
    bis: float
    sprecher: int
    text: str


class Satz(BaseModel):
    nr: int
    von: float                        # Lage in der neuen Tonspur; noch nicht gesprochen: seine Zeit in der Aufnahme
    bis: float
    sprecher: int
    text: str
    original: str | None = None
    gesprochen: bool = False
    original_s: float | None = None
    platz_s: float | None = None      # so viel Zeit hat er, ohne den nächsten zu verdrängen
    normal_s: float | None = None     # so lange dauert er ungestaucht
    faktor: float = 1.0


class Zeitachse(BaseModel):
    revision: str
    dauer_s: float
    sprecher: int
    original: list[int] | None = None
    hintergrund: list[int] | None = None
    deutsch: list[int] | None = None
    ergebnis: list[int] | None = None
    wechsel: list[Wechsel] = Field(default_factory=list)
    saetze: list[Satz] = Field(default_factory=list)


class _Huelle(BaseModel):
    quelle: str
    werte: list[int]


def punkte(dauer_s: float | None) -> int:
    return min(PUNKTE_HOECHSTENS, max(200, int((dauer_s or 0) * PUNKTE_JE_S))) if dauer_s else PUNKTE_HOECHSTENS


def _huelle_datei(speicher: Path, bahn: Bahn) -> Path:
    return speicher / f"huelle-{bahn}.json"


def _huelle(speicher: Path, bahn: Bahn) -> _Huelle | None:
    try:
        return _Huelle.model_validate_json(_huelle_datei(speicher, bahn).read_bytes())
    except (OSError, ValidationError):
        return None


async def huelle_messen(ton: Tonarbeit, datei: Path, speicher: Path, bahn: Bahn, *, quelle: str, dauer_s: float | None, titel: str) -> None:
    """Hüllkurve einer Datei in den Zwischenspeicher des Plans; `quelle` ist ihre Fassung. Sie ist nur zum Ansehen da:
    misslingt sie, geht die Vertonung ohne sie weiter."""
    da = _huelle(speicher, bahn)
    if da is not None and da.quelle == quelle:
        return
    try:
        a = await ton.aufbereiten(datei, Aufbereiten(messen=Messen(wellenform=punkte(dauer_s))), [], titel=titel)
    except Exception as f:  # noqa: BLE001 - siehe oben
        log.warning("Hüllkurve %s nicht gemessen: %s", bahn, f)
        return
    if a.messwerte.wellenform:
        speicher.mkdir(parents=True, exist_ok=True)
        _huelle_datei(speicher, bahn).write_text(_Huelle(quelle=quelle, werte=a.messwerte.wellenform).model_dump_json(), "utf-8")


async def original_messen(ton: Tonarbeit, kw: Kellerwolke, haupt_id, speicher: Path, arbeit: Path, dauer_s: float | None, titel: str) -> None:
    try:
        knoten = await kw.knoten(haupt_id)
        fassung = knoten.etag or str(knoten.groesse)
        da = _huelle(speicher, "original")
        if da is not None and da.quelle == fassung:
            return
        datei = arbeit / f"huelle{Path(knoten.name).suffix.lower()}"
        await kw.herunterladen(haupt_id, datei)
    except Exception as f:  # noqa: BLE001 - nur zum Ansehen, siehe huelle_messen
        log.warning("Aufnahme für die Hüllkurve nicht geladen: %s", f)
        return
    try:
        await huelle_messen(ton, datei, speicher, "original", quelle=fassung, dauer_s=dauer_s, titel=titel)
    finally:
        datei.unlink(missing_ok=True)


class _Gesprochen(BaseModel):
    dauer_s: float
    welle: list[int]


def _gesprochen(plan: Plan, a: Abschnitt, speicher: Path) -> _Gesprochen | None:
    """Was von diesem Abschnitt im Zwischenspeicher liegt, wenn es zu seinem heutigen Text und seiner Stimme gehört."""
    datei = abschnitt_datei(speicher, a.nr, a.soll(plan.rolle(a.rolle), plan.sprache))
    if not datei.is_file():
        return None
    try:
        welle = Fertiges.model_validate_json(beleg_datei(datei).read_bytes()).welle
    except (OSError, ValidationError):
        if a.gesprochen_als is None:          # noch ohne Beleg: der Abschnitt entsteht gerade
            return None
        welle = []
    return _Gesprochen(dauer_s=wav.dauer(datei), welle=welle)


def _zeitgenau(plan: Plan, da: dict[int, _Gesprochen], nummer: dict[str, int], einst: AppEinstellungen) -> list[Satz]:
    fenster = [Fenster(a.start or 0.0, a.ende or 0.0, da[a.nr].dauer_s if a.nr in da else (a.ende or 0.0) - (a.start or 0.0))
               for a in plan.abschnitte]
    lagen = legen(fenster, quelle_ende=plan.quelle_dauer_s, komfort=einst.komfort, hoechstens=einst.hoechstens,
                  spaeter=einst.spaeter_hoechstens)
    saetze = []
    for a, f, lage in zip(plan.abschnitte, fenster, lagen, strict=True):
        fertig = da.get(a.nr)
        saetze.append(Satz(
            nr=a.nr, von=round(lage.beginn if fertig else f.start, 3),
            bis=round(lage.beginn + lage.laenge(f.dauer_s) if fertig else f.ende, 3), sprecher=nummer[a.rolle], text=a.text,
            original=a.original, gesprochen=fertig is not None, original_s=round(f.ende - f.start, 3), platz_s=lage.platz_s,
            normal_s=round(fertig.dauer_s, 3) if fertig else None, faktor=round(lage.stauchung, 3) if fertig else 1.0))
    return saetze


def _hintereinander(plan: Plan, da: dict[int, _Gesprochen], nummer: dict[str, int], einst: AppEinstellungen) -> list[Satz]:
    saetze, t = [], 0.0
    for a in plan.abschnitte:
        fertig = da.get(a.nr)
        dauer = fertig.dauer_s if fertig else len(a.text) / einst.sprechtempo
        saetze.append(Satz(nr=a.nr, von=round(t, 3), bis=round(t + dauer, 3), sprecher=nummer[a.rolle], text=a.text,
                           gesprochen=fertig is not None, normal_s=round(fertig.dauer_s, 3) if fertig else None))
        t += dauer + a.pause_danach_s
    return saetze


def _stimme(saetze: list[Satz], da: dict[int, _Gesprochen], dauer_s: float) -> list[int] | None:
    """Die Hüllkurven der gesprochenen Sätze an ihren Stellen, eine Kurve über die ganze Dauer."""
    if not da or dauer_s <= 0:
        return None
    n = punkte(dauer_s)
    kurve = [0] * n
    for s in saetze:
        fertig = da.get(s.nr)
        if fertig is None or not fertig.welle:
            continue
        erster, letzter = int(s.von / dauer_s * n), min(n, max(int(s.bis / dauer_s * n), int(s.von / dauer_s * n) + 1))
        for i in range(erster, letzter):
            kurve[i] = fertig.welle[min(len(fertig.welle) - 1, (i - erster) * len(fertig.welle) // (letzter - erster))]
    return kurve


def _bauen(plan: Plan, speicher: Path, einst: AppEinstellungen) -> Zeitachse:
    da = {a.nr: g for a in plan.abschnitte if (g := _gesprochen(plan, a, speicher)) is not None}
    nummer = {r.kennung: i + 1 for i, r in enumerate(plan.rollen)}
    zeitgenau = plan.art == "zeitgenau"
    saetze = (_zeitgenau if zeitgenau else _hintereinander)(plan, da, nummer, einst)
    dauer = max(plan.quelle_dauer_s or 0.0, max((s.bis for s in saetze), default=0.0))
    original, hintergrund = _huelle(speicher, "original"), _huelle(speicher, "hintergrund")
    vollstaendig = plan.ergebnis is not None and len(da) == len(plan.abschnitte)
    z = Zeitachse(
        revision="", dauer_s=round(dauer, 3), sprecher=len({s.sprecher for s in saetze}),
        original=original.werte if original else None, hintergrund=hintergrund.werte if hintergrund else None,
        deutsch=_stimme(saetze, da, dauer), ergebnis=plan.ergebnis.wellenform or None if vollstaendig and plan.ergebnis else None,
        wechsel=[Wechsel(von=a.start or 0.0, bis=a.ende or 0.0, sprecher=nummer[a.rolle], text=a.original or a.text)
                 for a in plan.abschnitte] if zeitgenau else [],
        saetze=saetze)
    return z.model_copy(update={"revision": hashlib.sha256(json.dumps(z.model_dump(), sort_keys=True).encode()).hexdigest()[:16]})


async def zeitachse(plan: Plan, speicher: Path, einst: AppEinstellungen) -> Zeitachse:
    return await asyncio.to_thread(_bauen, plan, speicher, einst)
