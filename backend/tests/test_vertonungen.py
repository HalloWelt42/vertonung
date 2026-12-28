"""Die gemeinsame Liste (TV-29): eigene Pläne und Videos aus einem nachgestellten TubeVault, abhaken, löschen, Tonspuren,
Zeitachse; und was gilt, wenn TubeVault fehlt."""

import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from appkern.ton import TonHier

from app.main import app_bauen
from app.modell.plan import Ergebnis, StimmWahl
from app.planen import Segment, aus_segmenten, aus_text
from app.werk.werk import Werk
from app.zeitachse import huelle_messen
from tests.test_app import kellerwolke
from tests.test_werk import Schein, ausfuehren
from tests.schein import Haeppchen, ton

SERENA = StimmWahl(art="katalog", name="serena")
SPUR = {"id": 7, "video_id": "v1", "language": "de", "voice": "Zeit", "is_default": True, "background": True, "version": "0.29.0",
        "file_size": 5_200_000, "duration": 600.0, "created_at": "2026-12-27 10:00:00"}


class ScheinTubeVault:
    """Antwortet in der Form von TubeVaults /api/dubbing und merkt sich, was verlangt wurde."""

    def __init__(self) -> None:
        self.verlangt: list[tuple[str, str, dict | None]] = []
        self.weg = False
        self.ausweise: list[str | None] = []
        basis = {"channel_name": "Kanal", "duration": 600.0, "source_language": "en", "folder": "Kanal/v", "failure": None}
        self.videos = [
            {**basis, "video_id": "v2", "title": "Läuft gerade", "state": "working", "date": "2026-12-28 09:00:00", "tracks": [],
             "bytes": 0, "request": {"id": 11, "video_id": "v2", "voice": "Zeit", "progress": 0.4, "note": "Abschnitt 3 von 9"}},
            {**basis, "video_id": "v1", "title": "Neues Video", "state": "new", "date": "2026-12-27 10:00:00",
             "tracks": [SPUR, {**SPUR, "id": 6, "is_default": False, "background": None, "version": None}], "bytes": 10_400_000, "request": None},
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.ausweise.append(request.headers.get("authorization"))
        if self.weg:
            raise httpx.ConnectError("aus")
        pfad, art = request.url.path, request.method
        daten = json.loads(request.content) if request.content else None
        if art != "GET":
            self.verlangt.append((art, pfad, daten))
        if pfad == "/api/dubbing/overview":
            return httpx.Response(200, json={"enabled": True, "processing": True, "counts": {}, "worker": {"online": True}, "running": [
                {"request": self.videos[0]["request"], "activity": "Satz 3 von 9", "steps": [
                    {"key": "transcript", "label": "Transkript", "state": "done", "percent": None},
                    {"key": "speak", "label": "Sprechen", "state": "current", "percent": 33}]}]})
        if pfad == "/api/dubbing/videos":
            ab = int(request.url.params["offset"])
            return httpx.Response(200, json={"items": self.videos[ab:ab + 1], "total": len(self.videos)})     # seitenweise
        if pfad in ("/api/dubbing/videos/check", "/api/dubbing/videos/remove"):
            return httpx.Response(200, json={"video_ids": daten["video_ids"]})
        if pfad.startswith("/api/dubbing/videos/"):
            v = next((v for v in self.videos if v["video_id"] == pfad.rpartition("/")[2]), None)
            return httpx.Response(200, json=v) if v else httpx.Response(404, json={"detail": "nicht da"})
        if pfad == "/api/dubbing/requests":
            return httpx.Response(200, json={"queued": False, "reason": "Video ist schon vorgemerkt"})
        if pfad == "/api/player/v1/track/7":
            assert request.headers["range"] == "bytes=0-3"
            return httpx.Response(206, stream=Haeppchen(b"abcd"), headers={"content-range": "bytes 0-3/9", "content-type": "audio/mp4"})
        return httpx.Response(200, json={})


@pytest.fixture
async def aufbau(tmp_path: Path):
    tv = ScheinTubeVault()
    app = app_bauen(tmp_path / "daten", transport=httpx.MockTransport(
        lambda r: tv(r) if r.url.host == "tube.test" else kellerwolke(r)))
    await app.state.geruest.starten()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        await c.post("/api/v1/einrichtung", json={"kellerwolke_adresse": "http://kw.test", "kellerwolke_schluessel": "kw_app_x"})
        r = await c.post("/api/v1/anmeldung", json={"kennung": "probe", "passwort": "geheim"})
        c.headers["X-Kellerwolke-Sitzung"] = r.json()["token"]
        app.state.teile.einstellungen.tubevault_adresse = "http://tube.test/"
        yield app.state.teile, c, tv
    await app.state.geruest.stoppen()


async def eintragen(teile, name: str, ergebnis: bool, groesse: int | None = 1000):
    plan = aus_text(name, "Ein Satz.", SERENA)
    if ergebnis:
        plan.ergebnis = Ergebnis(knoten_id=uuid4(), pfad=f"Texte/{name}.mp3", dauer_s=3.0, erstellt_am=plan.geaendert_am, wellenform=[1, 2])
    plan_id = uuid4()
    await teile.verzeichnis.eintragen(plan, plan_id, uuid4(), f"Texte/{name}.md", {}, groesse=groesse if ergebnis else None)
    return plan_id


async def test_liste_fuehrt_beide_zusammen(aufbau):
    teile, c, tv = aufbau
    fertig, rest = await eintragen(teile, "Brief", True), await eintragen(teile, "Entwurf", False)
    s = (await c.get("/api/v1/vertonungen")).json()
    assert [(e["name"], e["zustand"]) for e in s["eintraege"]] == [
        ("Läuft gerade", "laeuft"), *sorted([("Neues Video", "neu"), ("Brief", "neu")], key=lambda x: x[0] != "Brief"),
        ("Entwurf", "reste")]
    assert s["summen"]["neu"] == {"anzahl": 2, "groesse": 10_401_000} and s["summen"]["reste"]["anzahl"] == 1
    laeuft = s["eintraege"][0]["lauf"]
    assert laeuft["schritt"] == "Satz 3 von 9" and [x["stand"] for x in laeuft["schritte"]] == ["fertig", "laeuft"]
    assert {q["kennung"]: q["angehalten"] for q in s["quellen"]} == {"eigen": None, "tubevault": False}
    nur = (await c.get("/api/v1/vertonungen", params={"zustand": "neu", "suche": "kanal video"})).json()
    assert [e["id"] for e in nur["eintraege"]] == ["tubevault:v1"] and nur["gesamt"] == 1
    assert [(x["id"], x["hintergrund"]) for x in nur["eintraege"][0]["spuren"]] == [("7", True), ("6", None)]

    # alle neuen mit einem Griff erledigt, eigene hier, Videos in TubeVault; und wieder zurück
    ids = (await c.post("/api/v1/vertonungen/erledigt", json={"erledigt": True})).json()["ids"]
    assert set(ids) == {f"eigen:{fertig}", "tubevault:v1"}
    assert ("POST", "/api/dubbing/videos/check", {"video_ids": ["v1"], "done": True}) in tv.verlangt
    assert (await c.get(f"/api/v1/vertonungen/eigen:{fertig}")).json()["zustand"] == "erledigt"
    await c.post("/api/v1/vertonungen/erledigt", json={"ids": [f"eigen:{fertig}", f"eigen:{rest}"], "erledigt": False})
    assert (await c.get(f"/api/v1/vertonungen/eigen:{fertig}")).json()["zustand"] == "neu"


async def test_neues_ergebnis_ist_wieder_neu(aufbau):
    from datetime import timedelta
    teile, _, _ = aufbau
    plan = aus_text("Brief", "Ein Satz.", SERENA)
    plan.ergebnis = Ergebnis(knoten_id=uuid4(), pfad="Texte/b.mp3", dauer_s=3.0, erstellt_am=plan.geaendert_am)
    i, haupt = uuid4(), uuid4()

    async def rein(groesse=None):
        await teile.verzeichnis.eintragen(plan, i, haupt, "Texte/b.md", {}, groesse=groesse)

    await rein(500)
    await teile.verzeichnis.erledigen([str(i)], True)
    await rein()                                                      # nur neu eingelesen: Haken und Größe bleiben
    e = await teile.verzeichnis.eintrag(i)
    assert e.erledigt_am and e.ergebnis_groesse == 500
    plan.ergebnis.erstellt_am += timedelta(minutes=1)
    await rein()
    e = await teile.verzeichnis.eintrag(i)
    assert e.erledigt_am is None and e.ergebnis_groesse is None


async def test_handlungen_gehen_an_tubevault(aufbau):
    _, c, tv = aufbau
    assert (await c.post("/api/v1/vertonungen/loeschen", json={"ids": ["tubevault:v1"]})).json()["ids"] == ["tubevault:v1"]
    assert (await c.delete("/api/v1/vertonungen/tubevault:v1/spuren/6")).status_code == 204
    assert (await c.post("/api/v1/vertonungen/tubevault:v1/spuren/6/standard")).json()["id"] == "tubevault:v1"
    assert (await c.post("/api/v1/vertonungen/tubevault:v2/abbrechen")).status_code == 204
    r = await c.post("/api/v1/vertonungen/tubevault:v1/neu", json={"stimme": "Zeit", "hintergrund": False})
    assert r.status_code == 409 and r.json()["detail"] == "Video ist schon vorgemerkt"
    assert (await c.post("/api/v1/quellen/tubevault/anhalten", json={"angehalten": True})).status_code == 204
    assert [(a, p) for a, p, _ in tv.verlangt] == [
        ("POST", "/api/dubbing/videos/remove"), ("DELETE", "/api/videos/v1/audio-tracks/6"),
        ("POST", "/api/videos/v1/audio-tracks/6/default"), ("POST", "/api/dubbing/requests/11/cancel"),
        ("POST", "/api/dubbing/requests"), ("PUT", "/api/settings/dub.processing_enabled")]
    assert tv.verlangt[-2][2]["background"] is False and tv.verlangt[-1][2] == {"value": "false"}
    r = await c.get("/api/v1/inhalt/videos/v1/spuren/7", headers={"range": "bytes=0-3"})
    assert r.status_code == 206 and r.content == b"abcd" and r.headers["content-range"] == "bytes 0-3/9"
    assert (await c.get("/api/v1/vertonungen/tubevault:gibtsnicht")).status_code == 404


async def test_ohne_tubevault_bleiben_die_eigenen(aufbau):
    teile, c, tv = aufbau
    await eintragen(teile, "Brief", True)
    tv.weg = True
    s = (await c.get("/api/v1/vertonungen")).json()
    assert [e["name"] for e in s["eintraege"]] == ["Brief"]
    stand = next(q for q in s["quellen"] if q["kennung"] == "tubevault")
    assert not stand["ok"] and "antwortet nicht" in stand["meldung"]
    assert (await c.post("/api/v1/vertonungen/tubevault:v2/abbrechen")).status_code == 502
    teile.einstellungen.tubevault_adresse = ""
    assert [q["kennung"] for q in (await c.get("/api/v1/vertonungen")).json()["quellen"]] == ["eigen"]


async def test_ausweis_nur_ueber_https(aufbau):
    """Hinter der gemeinsamen Anmeldung weist sich die App mit ihrem Schlüssel aus, unverschlüsselt gibt sie ihn nie preis."""
    teile, c, tv = aufbau
    await c.get("/api/v1/vertonungen")
    assert set(tv.ausweise) == {None}
    teile.einstellungen.tubevault_adresse = "https://tube.test"
    tv.ausweise.clear()
    assert (await c.get("/api/v1/vertonungen")).json()["gesamt"] == 2
    assert set(tv.ausweise) == {"Bearer kw_app_x"}


async def test_vertippte_adresse_legt_die_liste_nicht_lahm(aufbau):
    teile, c, _ = aufbau
    await eintragen(teile, "Brief", True)
    teile.einstellungen.tubevault_adresse = "http://tube.test:80y"
    s = (await c.get("/api/v1/vertonungen")).json()
    assert [e["name"] for e in s["eintraege"]] == ["Brief"]
    assert "Adresse" in next(q for q in s["quellen"] if q["kennung"] == "tubevault")["meldung"]
    assert (await c.get("/api/v1/inhalt/videos/v1/bild")).status_code == 502


async def test_nur_angemeldet(aufbau):
    _, c, _ = aufbau
    del c.headers["X-Kellerwolke-Sitzung"]
    c.cookies.clear()
    for pfad in ("vertonungen", "vertonungen/tubevault:v1", "inhalt/videos/v1/spuren/7", "inhalt/videos/v1/bild"):
        assert (await c.get(f"/api/v1/{pfad}")).status_code == 401, pfad
    assert (await c.post("/api/v1/vertonungen/loeschen", json={"ids": ["tubevault:v1"]})).status_code == 401


async def test_zeitachse_waechst_mit(aufbau, tmp_path):
    """Vor dem Sprechen die Lage der Aufnahme, danach die der neuen Stimme mit Hüllkurve und Stauchung."""
    from app.zeitachse import zeitachse
    teile, _, _ = aufbau
    seg = [Segment(1.0, 3.0, "Kurzer erster Satz.", "Anna"),
           Segment(3.2, 4.0, "Ein deutlich zu langer zweiter Satz, der nicht passt.", "Krüger"), Segment(5.0, 6.0, "Ruhe.", "Anna")]
    plan = aus_segmenten("Runde", seg, {}, SERENA, quelle=None, quelle_dauer_s=8.0)
    speicher = tmp_path / "speicher"
    vorher = await zeitachse(plan, speicher, teile.einstellungen)
    assert vorher.sprecher == 2 and vorher.deutsch is None and vorher.original is None and vorher.ergebnis is None
    assert [(s.von, s.bis, s.gesprochen) for s in vorher.saetze] == [(1.0, 3.0, False), (3.2, 4.0, False), (5.0, 6.0, False)]

    aufnahme = tmp_path / "aufnahme.wav"
    aufnahme.write_bytes(ton(8.0))
    await huelle_messen(TonHier(), aufnahme, speicher, "original", quelle="f1", dauer_s=8.0, titel="Probe")
    neu, _ = await ausfuehren(Werk(TonHier(), Schein(), ersatzstimme=lambda: "aiden"), plan, tmp_path)
    nachher = await zeitachse(neu, speicher, teile.einstellungen)
    assert nachher.revision != vorher.revision and nachher.revision == (await zeitachse(neu, speicher, teile.einstellungen)).revision
    assert len(nachher.original) == 200 and max(nachher.original) > 0
    zweiter = nachher.saetze[1]
    assert zweiter.gesprochen and zweiter.faktor == pytest.approx(neu.abschnitte[1].bericht.stauchung, abs=0.001) and zweiter.faktor > 1
    assert zweiter.bis - zweiter.von == pytest.approx(zweiter.normal_s / zweiter.faktor, abs=0.01) and nachher.saetze[2].platz_s
    n = len(nachher.deutsch)
    assert max(nachher.deutsch[int(1.2 / nachher.dauer_s * n):int(1.8 / nachher.dauer_s * n)]) > 0      # hier wird gesprochen
    assert max(nachher.deutsch[:int(0.9 / nachher.dauer_s * n)]) == 0                                    # hier noch nicht
