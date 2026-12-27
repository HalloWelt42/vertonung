"""TV-21: Ein Dienstauftrag, der vorzeitig endete, geht über die Dienstschnittstelle weiter statt neu zu beginnen; und die
Abschnitte verteilen sich auf die Rechner, auf denen der Sprechdienst liegt."""

import json
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from appkern.anmeldung import Konto
from appkern.leitstelle import Leitstelle

from app.main import app_bauen
from app.sprechen import Dienstnamen, Sprechdienst
from tests.test_app import kellerwolke


@pytest.fixture
async def app(tmp_path: Path):
    app = app_bauen(tmp_path / "daten", transport=httpx.MockTransport(kellerwolke))
    await app.state.geruest.starten()
    yield app
    await app.state.geruest.stoppen()


async def _auftrag(teile, zustand: str, app: str = "Nachvertoner") -> str:
    """Ein Dienstauftrag, wie er nach einem Lauf in der Datenbank steht."""
    kennung, haupt = str(uuid4()), uuid4()
    await teile.geruest.auftraege.db.ausfuehren(
        "INSERT INTO auftrag (id, art, titel, zustand, eingabe, zwischenstand, erstellt_am, von) VALUES (?,?,?,?,?,?,?,?)",
        (kennung, "dienst_vertonen", "Probe", zustand, json.dumps({"haupt_id": str(haupt), "name": "Probe"}),
         json.dumps({"plan_id": "p1"}), "2026-12-27T18:00:00+00:00", app))
    await teile.dienstablage.eintragen(kennung, haupt, app, behalten=False)
    return kennung


async def test_dienst_fortsetzen(app, monkeypatch):
    teile = app.state.teile
    konto = {"app": "Nachvertoner"}
    app.dependency_overrides[teile.geruest.pflicht.dependency] = lambda: Konto(id="1", name="probe", app=konto["app"])

    async def nichts(*_):
        return {}
    arten = teile.geruest.auftraege.arten
    monkeypatch.setitem(arten, "dienst_vertonen", replace(arten["dienst_vertonen"], arbeit=nichts))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        alt = await _auftrag(teile, "fehler")
        vorher = await teile.dienstablage.eine(alt)
        r = await c.post(f"/api/v1/dienst/{alt}/fortsetzen")
        assert r.status_code == 201, r.text
        neu = r.json()
        assert neu["id"] != alt and neu["wiederholung_von"] == alt
        zeile = await teile.geruest.auftraege.db.zeile("SELECT zwischenstand FROM auftrag WHERE id=?", (neu["id"],))
        assert json.loads(zeile["zwischenstand"])["plan_id"] == "p1"
        assert (await teile.dienstablage.eine(neu["id"])).haupt_id == vorher.haupt_id
        assert (await c.post(f"/api/v1/dienst/{alt}/fortsetzen")).status_code == 404       # gehört jetzt dem neuen
        fertig = await _auftrag(teile, "fertig")
        assert (await c.post(f"/api/v1/dienst/{fertig}/fortsetzen")).status_code == 409
        konto["app"] = "Fremdapp"
        fremd = await _auftrag(teile, "fehler")
        assert (await c.post(f"/api/v1/dienst/{fremd}/fortsetzen")).status_code == 404


class Auskunft:
    """Leitstelle, die ihre Modelle nennt und sich den Rechnerwunsch jeder Anfrage merkt."""

    def __init__(self, orte: list[tuple[str, str, str]] | None) -> None:
        self.orte, self.wuensche = orte, []

    def __call__(self, r: httpx.Request) -> httpx.Response:
        self.wuensche.append(r.headers.get("x-leitstelle-rechner"))
        if self.orte is None:
            return httpx.Response(502, text="Bad Gateway")
        je_modell: dict[str, list[dict]] = {}
        for modell, knoten, zustand in self.orte:
            je_modell.setdefault(modell, []).append({"knoten": knoten, "zustand": zustand})
        return httpx.Response(200, json={"data": [
            {"id": m, "x-leitstelle": {"knoten": o[0]["knoten"], "orte": o}} for m, o in je_modell.items()]})


def _dienst(auskunft: Auskunft) -> Sprechdienst:
    ls = Leitstelle("http://ls.test", "k", "Vertonung", client=httpx.AsyncClient(transport=httpx.MockTransport(auskunft)))
    return Sprechdienst(lambda: ls, lambda: Dienstnamen("fest", "klon", "klon-laufend"))


async def test_je_rechner_ein_sprechplatz_der_geladene_zuerst(app, monkeypatch):
    teile = app.state.teile
    auskunft = Auskunft([("klon", "mac-a", "aus"), ("klon", "mac-b", "bereit"), ("fest", "mac-a", "aus"),
                         ("klon", "mac-d", "schlaeft"), ("anderes", "mac-c", "bereit")])
    monkeypatch.setattr(teile, "dienst", _dienst(auskunft))
    plaetze = await teile.sprechplaetze()
    assert auskunft.wuensche == [None]                                       # die Auskunft selbst wünscht sich nichts
    for p in plaetze:
        await p._leitstelle().dienst("klon").json("GET", "/tts/voices")
    assert auskunft.wuensche[1:] == ["mac-b,mac-a", "mac-a,mac-b"]           # jeder zuerst einen anderen, mit Ausweichen
    monkeypatch.setattr(teile.einstellungen, "sprechplaetze", 1)
    assert await teile.sprechplaetze() == [teile.dienst]


@pytest.mark.parametrize("orte", [None, [], [("klon", "mac-a", "bereit"), ("klon", "mac-b", "nicht_erreichbar")]])
async def test_ohne_zweiten_rechner_bleibt_es_bei_einem_platz(app, monkeypatch, orte):
    teile = app.state.teile
    monkeypatch.setattr(teile, "dienst", _dienst(Auskunft(orte)))
    assert await teile.sprechplaetze() == [teile.dienst]
