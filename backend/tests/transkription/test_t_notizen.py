"""Notizen gegen eine nachgestellte Kellerwolke, über die ganze App: Hochladen in einen Ordner, Liste mit Anfang des
Textes, Suche im Namen und im Text, Umbenennen, Ordner, wo verwendet, Löschen; Änderungen von außen kommen von selbst an."""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from app.main import app_bauen
from app.transkription.ablage import orte

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from kellerwolke_schein import app_bauen as wolke_bauen, laufend  # noqa: E402

KLARTEXT = {"Authorization": "Bearer kw_app_klartext"}


@pytest.fixture
async def umgebung(tmp_path: Path):
    wolke = wolke_bauen()
    with laufend(wolke, 0) as adresse:
        app = app_bauen(tmp_path / "daten")
        await app.state.geruest.starten()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            await c.post("/api/v1/einrichtung", json={"kellerwolke_adresse": adresse, "kellerwolke_schluessel": "kw_app_vertonung"})
            token = (await c.post("/api/v1/anmeldung", json={"kennung": "admin", "passwort": "x"})).json()["token"]
            c.headers["X-Kellerwolke-Sitzung"] = token
            await asyncio.wait_for(app.state.teile.transkription.abgleich.bereit.wait(), 10)
            yield c, wolke.state.speicher
        await app.state.geruest.stoppen()


async def aufnehmen(c, name: str, ordner: str = "", saetze: tuple[str, ...] = ()) -> str:
    r = await c.post("/api/v1/aufnahmen", params={"name": f"{name}.wav", "ordner": ordner}, content=b"RIFF", headers={"content-type": "audio/wav"})
    assert r.status_code == 201, r.text
    kennung = r.json()["id"]
    if saetze:
        stuecke = [{"start": i * 5.0, "ende": i * 5.0 + 4, "text": t} for i, t in enumerate(saetze)]
        r = await c.post("/api/v1/transkripte", json={"quelle_id": kennung, "name": name, "sprache": "de", "stuecke": stuecke})
        assert r.status_code == 201, r.text
    return kennung


async def bis(pruefung) -> None:
    for _ in range(100):
        if await pruefung():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("kam nicht von selbst an")


async def test_liste_ordner_und_suche(umgebung):
    c, _ = umgebung
    garten = await aufnehmen(c, "Gartenplan", "Garten", ("Tomaten ans Südbeet.", "Saatgut bestellen."))
    await aufnehmen(c, "Einkauf")
    assert (await c.post("/api/v1/notizen/ordner", json={"ordner": "Ideen"})).status_code == 201

    s = (await c.get("/api/v1/notizen")).json()
    assert s["alle"] == s["gesamt"] == 2 and s["ordner"] == [{"ordner": "Garten", "anzahl": 1}, {"ordner": "Ideen", "anzahl": 0}]
    assert [e["name"] for e in s["eintraege"]] == ["Einkauf", "Gartenplan"]
    assert s["eintraege"][1]["anfang"] == "Tomaten ans Südbeet. Saatgut bestellen." and s["eintraege"][0]["transkript_id"] is None

    async def namen(**p):
        return [e["name"] for e in (await c.get("/api/v1/notizen", params=p)).json()["eintraege"]]
    assert await namen(ordner="Garten") == ["Gartenplan"] and await namen(ordner="") == ["Einkauf"]
    assert await namen(suche="einkauf") == ["Einkauf"] and await namen(suche="saatgut") == ["Gartenplan"]
    assert await namen(suche="saatgut", ordner="Ideen") == [] and await namen(suche="100%") == []
    treffer = (await c.get("/api/v1/notizen", params={"suche": "saatgut"})).json()["eintraege"][0]
    assert treffer["id"] == garten and treffer["fundstellen"][0]["zeit"] == 5.0


async def test_umbenennen_verschieben_und_belegte_namen(umgebung):
    c, wolke = umgebung
    a = await aufnehmen(c, "Gartenplan", "Garten", ("Tomaten ans Südbeet.",))
    b = await aufnehmen(c, "Einkauf")
    n = (await c.patch(f"/api/v1/notizen/{a}", json={"name": "Beete 2027", "ordner": "Alltag"})).json()
    assert (n["name"], n["ordner"]) == ("Beete 2027", "Alltag") and n["anfang"]
    assert wolke.finden("Apps/Vertonung/Aufnahmen/Alltag/Beete 2027.transkript.json")["haupt_id"] == a
    n = (await c.patch(f"/api/v1/notizen/{b}", json={"name": "Beete 2027", "ordner": "Alltag"})).json()
    assert wolke.knoten[b]["name"] == "Beete 2027 (2).wav" and n["ordner"] == "Alltag"
    assert (await c.patch(f"/api/v1/notizen/{b}", json={"ordner": ""})).json()["ordner"] == ""


async def test_wo_verwendet_nennt_jede_app_ihre_seiten(umgebung):
    c, _ = umgebung
    a = await aufnehmen(c, "Gartenplan")
    seiten = {"seiten": [{"kennung": "s1", "titel": "Gartenplan", "adresse": "https://klartext.test/s1"}]}
    assert (await c.put(f"/api/v1/notizen/{a}/verwendung", json=seiten)).status_code == 403      # ein Mensch, keine App
    async with httpx.AsyncClient(transport=c._transport, base_url="http://t", headers=KLARTEXT) as klartext:
        assert (await klartext.put(f"/api/v1/notizen/{a}/verwendung", json=seiten)).json()[0]["app"] == "Klartext"
        assert (await c.get(f"/api/v1/notizen/{a}")).json()["verwendet"][0]["titel"] == "Gartenplan"
        await klartext.put(f"/api/v1/notizen/{a}/verwendung", json={"seiten": []})
    assert (await c.get(f"/api/v1/notizen/{a}")).json()["verwendet"] == []


async def test_loeschen_nimmt_den_text_mit_ordner_nur_leer(umgebung):
    c, wolke = umgebung
    a = await aufnehmen(c, "Gartenplan", "Garten", ("Tomaten ans Südbeet.",))
    assert (await c.delete("/api/v1/notizen/ordner", params={"ordner": "Garten"})).status_code == 409
    assert (await c.delete(f"/api/v1/aufnahmen/{a}", params={"mit_transkripten": True})).status_code == 204

    async def leer():                                      # der Abgleich liest vielleicht gerade noch das Anlegen nach
        return (await c.get("/api/v1/notizen")).json()["alle"] == (await c.get("/api/v1/transkripte")).json()["gesamt"] == 0
    await bis(leer)
    assert len(wolke.papierkorb) == 2
    assert (await c.delete("/api/v1/notizen/ordner", params={"ordner": "Garten"})).status_code == 204
    assert (await c.get("/api/v1/notizen")).json()["ordner"] == []


async def test_aenderungen_von_aussen_kommen_von_selbst_an(umgebung):
    c, wolke = umgebung
    await aufnehmen(c, "Gartenplan", "Garten", ("Tomaten ans Südbeet.",))
    k = wolke.finden("Apps/Vertonung/Aufnahmen/Garten")

    async def liste() -> dict:
        return (await c.get("/api/v1/notizen")).json()
    k["name"] = "Beete"                                    # in der Kellerwolke umbenannt: gemeldet wird nur der Ordner
    wolke.melden(k, "umbenannt")

    async def umbenannt():
        s = await liste()
        return s["ordner"] == [{"ordner": "Beete", "anzahl": 1}] and s["eintraege"][0]["ordner"] == "Beete"
    await bis(umbenannt)
    fremd = wolke.inhalt(wolke.neu("Anruf.m4a", wolke.ordner("Apps/Vertonung/Aufnahmen")["id"], "datei", inhaltstyp="audio/mp4"), b"x")

    async def dazu():
        return "Anruf" in [e["name"] for e in (await liste())["eintraege"]]
    await bis(dazu)
    begleiter = wolke.neu("Anruf.sprache.mp3", fremd["parent_id"], "datei", inhaltstyp="audio/mpeg", haupt_id=fremd["id"], rolle="sprache")
    wolke.inhalt(begleiter, b"x")
    dienst = wolke.neu("Folge.mp4", wolke.ordner("Apps/Vertonung/Dienst/TubeVault")["id"], "datei", inhaltstyp="video/mp4")
    wolke.inhalt(dienst, b"x")
    wolke.melden(k, "geloescht")                           # der ganze Ordner in den Papierkorb
    for x in wolke.darunter(k):
        wolke.papierkorb[x["id"]] = wolke.knoten.pop(x["id"])

    async def nur_anruf():
        return [e["name"] for e in (await liste())["eintraege"]] == ["Anruf"] and (await c.get("/api/v1/transkripte")).json()["gesamt"] == 0
    await bis(nur_anruf)


async def test_filter_nach_text_und_sprache(umgebung):
    c, _ = umgebung
    await aufnehmen(c, "Gartenplan", saetze=("Tomaten ans Südbeet.",))
    await aufnehmen(c, "Einkauf")

    async def namen(**p):
        return [e["name"] for e in (await c.get("/api/v1/notizen", params=p)).json()["eintraege"]]
    assert (await c.get("/api/v1/notizen")).json()["ohne_text"] == 1
    assert await namen(text="ohne") == ["Einkauf"] and await namen(text="mit") == ["Gartenplan"]
    assert await namen(sprache="de") == ["Gartenplan"] and await namen(sprache="en") == [] and await namen(sprecher="Mara") == []


async def test_nur_die_aufnahme_weg_der_text_bleibt_eine_notiz(umgebung):
    c, wolke = umgebung
    a = await aufnehmen(c, "Gartenplan", "Garten", ("Tomaten ans Südbeet.",))
    tid = (await c.get(f"/api/v1/notizen/{a}")).json()["transkript_id"]
    assert (await c.delete(f"/api/v1/aufnahmen/{a}")).status_code == 204

    async def pruefen(name: str, ordner: str) -> None:
        async def so():
            s = (await c.get("/api/v1/notizen")).json()
            zeilen = [(e["id"], e["art"], e["name"], e["ordner"], e["transkript_id"]) for e in s["eintraege"]]
            return zeilen == [(tid, "text", name, ordner, tid)] and s["ohne_text"] == 0
        await bis(so)
    await pruefen("Gartenplan", "Garten")
    assert (await c.patch(f"/api/v1/notizen/{tid}", json={"name": "Beete", "ordner": ""})).status_code == 200
    assert wolke.knoten[tid]["name"] == "Beete.transkript.json"
    await pruefen("Beete", "")
    assert (await c.delete(f"/api/v1/transkripte/{tid}")).status_code == 204

    async def leer():
        return (await c.get("/api/v1/notizen")).json()["alle"] == 0
    await bis(leer)


async def test_aufnahmezeit_bleibt_bei_eingriffen_an_der_datei(umgebung):
    """HELF-711: Nach einem Umzug zeigten alle Notizen dessen Uhrzeit, weil die letzte Änderung der Datei galt."""
    c, _ = umgebung
    alt = await aufnehmen(c, "Aufnahme 2026-10-30 11-28")
    neu = await aufnehmen(c, "Einkauf")

    async def liste():
        return (await c.get("/api/v1/notizen")).json()["eintraege"]
    vorher = {e["id"]: e for e in await liste()}
    assert datetime.fromisoformat(vorher[alt]["aufgenommen_am"]) == datetime(2026, 10, 30, 11, 28).astimezone()

    r = await c.patch(f"/api/v1/notizen/{alt}", json={"ordner": "Umzug"})
    assert r.status_code == 200, r.text

    async def angekommen():
        return next(e for e in await liste() if e["id"] == alt)["geaendert_am"] != vorher[alt]["geaendert_am"]
    await bis(angekommen)
    nachher = await liste()
    assert [e["id"] for e in nachher] == [neu, alt]
    assert {e["id"]: e["aufgenommen_am"] for e in nachher} == {k: e["aufgenommen_am"] for k, e in vorher.items()}
    einzeln = (await c.get(f"/api/v1/aufnahmen/{alt}")).json()
    assert datetime.fromisoformat(einzeln["aufgenommen_am"]) == datetime.fromisoformat(vorher[alt]["aufgenommen_am"])


@pytest.mark.parametrize(("name", "zeit"), [
    ("Aufnahme 2026-10-30 11-28.webm", datetime(2026, 10, 30, 11, 28)),
    ("Runde_28-10-2026_22-36-49.mp3", datetime(2026, 10, 28, 22, 36, 49)),
    ("Runde 2026-10-30.webm", None),                     # nur der Tag: keine Uhrzeit erfinden
    ("Runde 2026-13-40 11-28.webm", None),
    ("20260429-Runde-142196.mp3", None),
])
def test_zeit_im_namen(name, zeit):
    assert orte.zeit_im_namen(name) == (zeit.astimezone() if zeit else None)


async def test_aelterer_text_geht_vor_und_ohne_zone_gilt_ortszeit(umgebung):
    """Altbestand: Der Text entstand Monate vor dem Hochladen der Datei, seine Zeit steht ohne Zone da."""
    c, _ = umgebung
    kennung = await aufnehmen(c, "Runde", saetze=("Guten Morgen.",))
    db = c._transport.app.state.teile.transkription.notizen.db
    await db.ausfuehren("UPDATE transkript SET erstellt_am = '2026-04-14T16:02:25' WHERE quelle_id = ?", (kennung,))
    e = (await c.get("/api/v1/notizen")).json()["eintraege"][0]
    assert datetime.fromisoformat(e["aufgenommen_am"]) == datetime(2026, 4, 14, 16, 2, 25).astimezone()
