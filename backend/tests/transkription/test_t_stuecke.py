"""Aufnahmen in Stücken (HELF-719): zusammensetzen, Abriss, später doch noch der Rest. Kellerwolke nachgestellt, Tondienst
echt; die Stücke sind Teile einer wirklichen WebM-Datei, wie sie der Browser alle zwei Sekunden abgibt."""

import asyncio
import time
from pathlib import Path

import pytest

from app.transkription.stuecke import Stuecke

from tests.transkription.test_t_tonziel import auftraege, browserton, eigenschaften, hochladen, umgebung  # noqa: F401 - Umgebung

WEG = "/api/v1/aufnahmen/laufend/geraet-0001"
KOPF = {"name": "Notiz.webm", "typ": "audio/webm;codecs=opus", "marker": [{"zeit": 1.5, "titel": "Marker 1"}]}


def zerlegt(daten: bytes, n: int) -> list[bytes]:
    g = len(daten) // n + 1
    return [daten[i:i + g] for i in range(0, len(daten), g)]


async def schicken(c, stuecke: list[bytes], nummern=None, kopf=KOPF) -> None:
    assert (await c.put(WEG, json=kopf)).status_code == 200
    for i in nummern if nummern is not None else range(len(stuecke)):
        assert (await c.put(f"{WEG}/stuecke/{i}", content=stuecke[i])).status_code == 204


async def fertig(c, n: int, kopf=KOPF):
    return await c.post(f"{WEG}/abschliessen", json={"anzahl": n, "kopf": kopf})


def dienst(c):
    return c._transport.app.state.teile.transkription.stuecke


async def abgerissen(c, minuten: float = 11) -> None:
    await dienst(c).pruefen(time.time() + minuten * 60)


async def test_vertauscht_doppelt_und_lueckenhaft(umgebung, tmp_path: Path):  # noqa: F811
    c, speicher = umgebung
    ganz = browserton(tmp_path / "a.webm", 6)
    s = zerlegt(ganz, 5)
    await schicken(c, s, [0, 1, 1, 4, 3])
    assert (await c.put(WEG, json=KOPF)).json()["lueckenlos"] == 2
    r = await fertig(c, 5)
    assert r.status_code == 409 and r.json()["fehlend"] == [2] and not (await c.get("/api/v1/notizen")).json()["eintraege"]
    await schicken(c, s, [2])
    r = await fertig(c, 5)
    kennung = r.json()["aufnahme_id"]
    assert speicher.versionen[kennung][-1][1] == ganz and speicher.knoten[kennung]["name"] == "Notiz.webm"
    assert speicher.knoten[kennung]["felder"]["marker"] == [{"zeit": 1.5, "titel": "Marker 1"}]
    # die Antwort ging verloren, das Gerät fragt noch einmal: dieselbe Notiz, keine zweite
    assert (await fertig(c, 5)).json()["aufnahme_id"] == kennung
    assert len((await c.get("/api/v1/notizen")).json()["eintraege"]) == 1
    assert not list(dienst(c).wurzel.glob("*/stuecke/*"))


async def test_abriss_wird_gueltige_notiz_und_der_rest_ergaenzt_sie(umgebung, tmp_path: Path):  # noqa: F811
    c, speicher = umgebung
    ganz = browserton(tmp_path / "a.webm", 10)
    s = zerlegt(ganz, 10)
    kopf = {**KOPF, "ziel": {"format": "mp3", "kbit": 64, "kanaele": 1}}
    await schicken(c, s, [0, 1, 2, 3, 4, 6], kopf)                        # Stück 5 fehlt: genommen wird, was lückenlos ist
    await abgerissen(c, 5)
    assert not (await c.get("/api/v1/notizen")).json()["eintraege"]       # noch in der Frist
    await abgerissen(c)
    await abgerissen(c)
    (n,) = (await c.get("/api/v1/notizen")).json()["eintraege"]
    assert [a["zustand"] for a in await auftraege(c, "umwandeln")] == ["fertig"]
    assert speicher.knoten[n["id"]]["name"] == "Notiz.mp3"
    kurz = await eigenschaften(speicher, n["id"], tmp_path)
    assert kurz.kodierung == "mp3" and 3.5 < kurz.dauer_s < 6
    # das Gerät ist wieder da
    r = (await c.put(WEG, json=kopf)).json()
    assert r["aufnahme_id"] == n["id"] and r["lueckenlos"] == 5 and not r["endgueltig"]
    await schicken(c, s, [5, 7, 8, 9], kopf)
    assert (await fertig(c, 10, kopf)).json()["aufnahme_id"] == n["id"]
    assert [a["zustand"] for a in await auftraege(c, "umwandeln")] == ["fertig", "fertig"]
    lang = await eigenschaften(speicher, n["id"], tmp_path)
    assert lang.kodierung == "mp3" and lang.dauer_s == pytest.approx(10, abs=0.15)
    assert speicher.knoten[n["id"]]["name"] == "Notiz.mp3" and "abgerissen" not in speicher.knoten[n["id"]]["felder"]
    assert len((await c.get("/api/v1/notizen")).json()["eintraege"]) == 1


async def test_bearbeitete_notiz_bleibt_und_die_ganze_kommt_daneben(umgebung, tmp_path: Path):  # noqa: F811
    c, speicher = umgebung
    s = zerlegt(browserton(tmp_path / "a.webm", 6), 6)
    await schicken(c, s, [0, 1, 2])
    await abgerissen(c)
    (n,) = (await c.get("/api/v1/notizen")).json()["eintraege"]
    r = await c.post("/api/v1/transkripte", json={"quelle_id": n["id"], "name": "Notiz", "sprache": "de",
                                                  "stuecke": [{"start": 0, "ende": 1, "text": "Schon bearbeitet"}]})
    assert r.status_code < 300, r.text
    await schicken(c, s, [3, 4, 5])
    neu = (await fertig(c, 6)).json()["aufnahme_id"]
    assert neu != n["id"] and speicher.knoten[neu]["name"] == "Notiz (vollständig).webm" and len(speicher.versionen[n["id"]]) == 1


async def test_verwerfen_nimmt_auch_die_notiz_aus_dem_abriss(umgebung, tmp_path: Path):  # noqa: F811
    c, speicher = umgebung
    s = zerlegt(browserton(tmp_path / "a.webm"), 3)
    await schicken(c, s)
    await abgerissen(c)
    (n,) = (await c.get("/api/v1/notizen")).json()["eintraege"]
    assert (await c.delete(WEG)).status_code == 204 and (await c.delete(WEG)).status_code == 204
    assert n["id"] in speicher.papierkorb and not (await c.get("/api/v1/notizen")).json()["eintraege"]
    assert (await c.put(f"{WEG}/stuecke/3", content=b"x")).status_code == 404 and not list(dienst(c).wurzel.iterdir())


async def test_verlustfrei_bekommt_seinen_kopf(umgebung, tmp_path: Path):  # noqa: F811
    c, speicher = umgebung
    roh = browserton(tmp_path / "a.wav", 4)
    pcm = roh[roh.index(b"data") + 8:]
    kopf = {"name": "Klar.wav", "typ": "audio/wav", "pcm": {"rate": 48000, "kanaele": 2}}
    await schicken(c, zerlegt(pcm, 4), [0, 1], kopf)
    await abgerissen(c)
    (n,) = (await c.get("/api/v1/notizen")).json()["eintraege"]
    e = await eigenschaften(speicher, n["id"], tmp_path)
    assert e.dauer_s == pytest.approx(2, abs=0.05) and e.kanaele == 2 and e.rate == 48000


async def test_weiter_aufgenommen_und_abgerissen(umgebung, tmp_path: Path):  # noqa: F811
    c, speicher = umgebung
    ziel = await hochladen(c, "Gespraech.webm", browserton(tmp_path / "a.webm"))
    s = zerlegt(browserton(tmp_path / "b.webm", 4), 4)
    kopf = {**KOPF, "fortsetzen": ziel, "marker": []}
    await schicken(c, s, [0, 1], kopf)
    await abgerissen(c)
    (a,) = await auftraege(c, "fortsetzen")
    assert a["zustand"] == "fertig" and 4 < a["ergebnis"]["dauer_s"] < 6
    assert len((await c.get("/api/v1/notizen")).json()["eintraege"]) == 1


async def test_kellerwolke_weg_spaeter_noch_einmal(umgebung, tmp_path: Path, monkeypatch):  # noqa: F811
    c, _ = umgebung
    await schicken(c, zerlegt(browserton(tmp_path / "a.webm"), 3))
    ordner = dienst(c).teile.transkripte.ordner

    async def weg():
        raise RuntimeError("nicht erreichbar")
    monkeypatch.setattr(dienst(c).teile.transkripte, "ordner", weg)
    await abgerissen(c)
    assert len(dienst(c).nummern("geraet-0001")) == 3
    monkeypatch.setattr(dienst(c).teile.transkripte, "ordner", ordner)
    await abgerissen(c)
    assert len((await c.get("/api/v1/notizen")).json()["eintraege"]) == 1
    await asyncio.sleep(0)


async def test_server_neu_gestartet(umgebung, tmp_path: Path):  # noqa: F811
    c, speicher = umgebung
    ganz = browserton(tmp_path / "a.webm", 4)
    s = zerlegt(ganz, 4)
    await schicken(c, s, [0, 1])
    (dienst(c)._ordner("geraet-0001") / "stuecke" / ".000002.bin.halb").write_bytes(s[2][:50])     # mitten im Schreiben gestorben
    neu = Stuecke(dienst(c).teile)
    c._transport.app.state.teile.transkription.stuecke = neu
    spaet = time.time() + 3600
    neu._seit = spaet - 60                                                # lange aus, seit einer Minute wieder da
    await neu.pruefen(spaet)
    assert not (await c.get("/api/v1/notizen")).json()["eintraege"]       # die Geräte bekommen erst ihre Frist
    assert (await c.put(WEG, json=KOPF)).json()["lueckenlos"] == 2
    await schicken(c, s, [2, 3])
    kennung = (await fertig(c, 4)).json()["aufnahme_id"]
    assert speicher.versionen[kennung][-1][1] == ganz


async def test_falsches_wird_abgewiesen_und_leeres_vergeht(umgebung):  # noqa: F811
    c, _ = umgebung
    assert (await c.put("/api/v1/aufnahmen/laufend/..%2F..%2Fboese", json=KOPF)).status_code in (404, 405, 422)
    assert (await c.put(WEG, json={**KOPF, "name": "ohne Endung"})).status_code == 422
    assert (await c.put(f"{WEG}/stuecke/0", content=b"x")).status_code == 404
    assert (await c.put(WEG, json=KOPF)).status_code == 200
    assert (await fertig(c, 0)).json() == {"aufnahme_id": None}
    assert not list(dienst(c).wurzel.iterdir())
    sitzung = c.headers.pop("X-Kellerwolke-Sitzung")
    assert (await c.put(WEG, json=KOPF)).status_code == 401
    c.headers["X-Kellerwolke-Sitzung"] = sitzung
