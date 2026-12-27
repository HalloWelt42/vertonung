"""Ein Video kommt mit Text, aber ohne Sprecher (so schickt es TubeVault): der ganze Weg bis zur fertigen Tonspur gegen
eine nachgestellte Kellerwolke und Leitstelle, der Ton rechnet echt."""

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

from app.main import app_bauen
from tests.schein import ADRESSE, ScheinLeitstelle, Weiche, ton_stereo

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import kellerwolke_schein  # noqa: E402

SEGMENTE = [{"start": 0.5, "ende": 9.0, "text": "What is in here? I do not know. Why did you mix it?"},
            {"start": 11.0, "ende": 14.0, "text": "This is ginger. It is raw."}]
WECHSEL = [(0.5, 2.4, "A"), (3.0, 5.4, "B"), (6.4, 9.0, "A"), (11.0, 14.0, "B")]


async def vertonen(ordner: Path, schein: ScheinLeitstelle, werte: dict | None = None) -> list[dict]:
    """Aufnahme schicken, auf das Ende warten; liefert die Sätze der neuen Tonspur."""
    weiche = Weiche(schein)
    app = app_bauen(ordner / "daten", transport=weiche)
    g = app.state.geruest
    with kellerwolke_schein.laufend(kellerwolke_schein.app_bauen(), 0) as kw:
        await g.starten()
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=30) as c:
                r = await c.post("/api/v1/einrichtung", json={"kellerwolke_adresse": kw, "kellerwolke_schluessel": "kw_app_vertonung"})
                assert r.status_code == 200, r.text
                r = await c.post("/api/v1/anmeldung", json={"kennung": "probe", "passwort": "probe"})
                h = {"X-Kellerwolke-Sitzung": r.json()["token"]}
                r = await c.patch("/api/v1/einstellungen", headers=h, json={"werte": {
                    "leitstelle_adresse": ADRESSE, "leitstelle_schluessel": "ls_probe", "stimme_vorgabe": "serena", **(werte or {})}})
                assert r.status_code == 200, r.text
                r = await c.post("/api/v1/dienst/vertonen", headers=h, files={"datei": ("Probe.wav", ton_stereo(16.0), "audio/wav")},
                                 data={"name": "Probe", "ausgangssprache": "en", "sprache": "de", "segmente": json.dumps(SEGMENTE)})
                assert r.status_code == 201, r.text
                nr = r.json()["id"]
                for _ in range(300):
                    a = (await c.get(f"/api/v1/auftraege/{nr}", headers=h)).json()
                    if a["zustand"] not in ("wartet", "laeuft"):
                        break
                    await asyncio.sleep(0.1)
                assert a["zustand"] == "fertig", a
                return (await c.get(f"/api/v1/dienst/{nr}/texte", headers=h)).json()["uebersetzung"]["segmente"]
        finally:
            await g.stoppen()
            await weiche.aclose()


@pytest.fixture(autouse=True)
def zuegig(monkeypatch):
    monkeypatch.setattr("app.dienst.WARTEN_S", 0.05)


async def test_jeder_antwortet_zu_seiner_zeit(tmp_path: Path):
    schein = ScheinLeitstelle()
    schein.wechsel = WECHSEL
    saetze = await vertonen(tmp_path, schein)
    assert [x["text"] for x in saetze] == ["DE: What is in here?", "DE: I do not know.", "DE: Why did you mix it?",
                                           "DE: This is ginger. It is raw."]
    assert [x["sprecher"] for x in saetze] == ["Sprecher 1", "Sprecher 2", "Sprecher 1", "Sprecher 2"]
    assert [x["start"] for x in saetze] == pytest.approx([0.5, 3.0, 6.4, 11.0], abs=0.05)
    assert schein.getrennt == ["klangwerk-hoeren-moss"]


async def test_faellt_der_dienst_aus_trennt_der_eingestellte(tmp_path: Path):
    schein = ScheinLeitstelle()
    schein.wechsel, schein.trennt_nicht = WECHSEL, {"klangwerk-hoeren-moss"}
    saetze = await vertonen(tmp_path, schein)
    assert schein.getrennt == ["klangwerk-hoeren-moss", "klangwerk-trennen"]
    assert [x["sprecher"] for x in saetze] == ["Sprecher 1", "Sprecher 2", "Sprecher 1", "Sprecher 2"]


async def test_trennt_keiner_laeuft_die_vertonung_trotzdem(tmp_path: Path):
    schein = ScheinLeitstelle()
    schein.wechsel, schein.trennt_nicht = WECHSEL, {"klangwerk-hoeren-moss", "klangwerk-trennen"}
    assert len(await vertonen(tmp_path, schein)) == 2


async def test_abgeschaltet_bleiben_die_abschnitte_wie_sie_kamen(tmp_path: Path):
    schein = ScheinLeitstelle()
    schein.wechsel = WECHSEL
    saetze = await vertonen(tmp_path, schein, {"sprecher_schneiden": False})
    assert [x["text"] for x in saetze] == ["DE: What is in here? I do not know. Why did you mix it?", "DE: This is ginger. It is raw."]
    assert schein.getrennt == []
