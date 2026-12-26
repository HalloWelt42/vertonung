"""Aufnahme im gewählten Format (HELF-713) gegen eine nachgestellte Kellerwolke und den echten Tondienst: WebM wird MP3,
Opus oder WAV bleibt, was schon passt; Weiteraufnehmen erhält Stereo; Name, Text und andere Notizen bleiben heil."""

import asyncio
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from app import beschreiben
from app.main import app_bauen
from app.transkription.ton import aneinander
from app.transkription.tonziel import Tonziel
from appkern.testen import Tondienst
from appkern.ton import Eigenschaften, Ton, programm

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from kellerwolke_schein import app_bauen as wolke_bauen, laufend  # noqa: E402
from leitstelle_schein import antworten  # noqa: E402


class Weiche(httpx.AsyncBaseTransport):
    def __init__(self, ablage: Path):
        self.echt, self.schein, self.ton = httpx.AsyncHTTPTransport(), httpx.MockTransport(antworten), Tondienst(ablage)

    async def handle_async_request(self, request):
        if request.url.host != "ls.test":
            return await self.echt.handle_async_request(request)
        return await (self.ton.transport if self.ton.zustaendig(request) else self.schein).handle_async_request(request)

    async def aclose(self):
        await self.echt.aclose()


def browserton(ziel: Path, sekunden: int = 3, kanaele: int = 2) -> bytes:
    """Wie der Browser: links ein tiefer, rechts ein hoher Ton."""
    subprocess.run([programm("ffmpeg"), "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"aevalsrc=0.3*sin(2*PI*300*t)|0.3*sin(2*PI*900*t):s=48000:d={sekunden}", "-ac", str(kanaele),
                    "-c:a", "libopus" if ziel.suffix == ".webm" else "pcm_s16le", str(ziel)], check=True)
    return ziel.read_bytes()


@pytest.fixture
async def umgebung(tmp_path: Path):
    wolke = wolke_bauen()
    with laufend(wolke, 0) as adresse:
        app = app_bauen(tmp_path / "daten", transport=Weiche(tmp_path / "tondienst"))
        await app.state.geruest.starten()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=30) as c:
            await c.post("/api/v1/einrichtung", json={"kellerwolke_adresse": adresse, "kellerwolke_schluessel": "kw_app_vertonung"})
            c.headers["X-Kellerwolke-Sitzung"] = (await c.post("/api/v1/anmeldung", json={"kennung": "admin", "passwort": "x"})).json()["token"]
            r = await c.patch("/api/v1/einstellungen", json={"werte": {"leitstelle_adresse": "http://ls.test", "leitstelle_schluessel": "ls_probe"}})
            assert r.status_code == 200, r.text
            await asyncio.wait_for(app.state.teile.transkription.abgleich.bereit.wait(), 10)
            yield c, wolke.state.speicher
        await app.state.geruest.stoppen()


async def hochladen(c, name: str, daten: bytes, **ziel) -> str:
    r = await c.post("/api/v1/aufnahmen", params={"name": name, **ziel}, content=daten, headers={"content-type": "audio/webm"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def auftraege(c, art: str) -> list[dict]:
    for _ in range(400):
        alle = (await c.get("/api/v1/auftraege", params={"art": art})).json()["eintraege"]
        if all(a["zustand"] not in ("wartet", "laeuft") for a in alle):
            return alle
        await asyncio.sleep(0.05)
    raise AssertionError("Auftrag wurde nicht fertig")


async def eigenschaften(speicher, kennung: str, tmp_path: Path) -> Eigenschaften:
    datei = tmp_path / f"probe-{speicher.knoten[kennung]['name']}"
    datei.write_bytes(speicher.versionen[kennung][-1][1])
    return await Ton().eigenschaften(datei)


async def test_webm_wird_mp3(umgebung, tmp_path: Path):
    c, speicher = umgebung
    kennung = await hochladen(c, "Notiz.webm", browserton(tmp_path / "a.webm"), format="mp3", kbit=64, kanaele=1)
    fertig = await auftraege(c, "umwandeln")
    assert [a["zustand"] for a in fertig] == ["fertig"], fertig
    k = speicher.knoten[kennung]
    assert k["name"] == "Notiz.mp3" and k["inhaltstyp"] == "audio/mpeg" and len(speicher.versionen[kennung]) == 2
    e = await eigenschaften(speicher, kennung, tmp_path)
    assert e.kodierung == "mp3" and e.kanaele == 1 and e.dauer_s == pytest.approx(3, abs=0.1)
    liste = (await c.get("/api/v1/notizen")).json()
    assert [n["name"] for n in liste["eintraege"]] == ["Notiz"] and liste["eintraege"][0]["auftrag"] is None


async def test_passendes_bleibt_und_belegtes_wird_nie_ueberdeckt(umgebung, tmp_path: Path):
    c, speicher = umgebung
    webm = browserton(tmp_path / "a.webm")
    opus = await hochladen(c, "Opus.webm", webm, format="opus", kbit=32, kanaele=1)
    assert not await auftraege(c, "umwandeln") and speicher.knoten[opus]["name"] == "Opus.webm"
    alt = await hochladen(c, "Doppelt.flac", b"alt")
    neu = await hochladen(c, "Doppelt.webm", webm, format="flac", kanaele=2)
    assert [a["zustand"] for a in await auftraege(c, "umwandeln")] == ["fertig"]
    assert speicher.knoten[alt]["name"] == "Doppelt.flac" and speicher.versionen[alt][-1][1] == b"alt"
    assert speicher.knoten[neu]["name"] == "Doppelt (2).flac"
    assert (await eigenschaften(speicher, neu, tmp_path)).kanaele == 2


async def test_weiter_aufnehmen_bleibt_stereo(umgebung, tmp_path: Path):
    c, speicher = umgebung
    kennung = await hochladen(c, "Gespraech.webm", browserton(tmp_path / "a.webm"), format="mp3", kbit=192, kanaele=2)
    r = await c.post(f"/api/v1/aufnahmen/{kennung}/fortsetzen", params={"name": "weiter.webm"},
                     content=browserton(tmp_path / "b.webm", 2), headers={"content-type": "audio/webm"})
    assert r.status_code == 201, r.text
    fertig = await auftraege(c, "fortsetzen")
    assert [a["zustand"] for a in fertig] == ["fertig"], fertig
    assert fertig[0]["ergebnis"]["ab_s"] == pytest.approx(3, abs=0.1) and fertig[0]["ergebnis"]["dauer_s"] == pytest.approx(5, abs=0.15)
    e = await eigenschaften(speicher, kennung, tmp_path)
    assert e.kodierung == "mp3" and e.kanaele == 2
    # links und rechts sind weiter verschieden, nicht zweimal dasselbe
    datei = tmp_path / f"probe-{speicher.knoten[kennung]['name']}"
    roh = subprocess.run([programm("ffmpeg"), "-loglevel", "error", "-ss", "4", "-i", str(datei), "-af", "pan=mono|c0=c0-c1", "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    assert max(abs(int.from_bytes(roh[i:i + 2], "little", signed=True)) for i in range(0, 8000, 2)) > 5000


def test_ziel_nie_mehr_als_aufgenommen():
    f = Tonziel(format="mp3", kbit=192, kanaele=2).tonformat(Eigenschaften(dauer_s=1, rate=44100, kanaele=1))
    assert (f.rate, f.kanaele, f.bitrate, f.kodierung) == (44100, 1, "192k", "libmp3lame")
    f = Tonziel(format="flac", kbit=64, kanaele=2).tonformat(Eigenschaften(dauer_s=1, rate=96000, kanaele=2))
    assert (f.rate, f.kanaele, f.bitrate) == (48000, 2, None)
    assert Tonziel(format="opus").tonformat(None).rate == 48000


def test_aneinander_nur_gleiches(tmp_path: Path):
    browserton(tmp_path / "a.wav", 1), browserton(tmp_path / "b.wav", 1, kanaele=1)
    aneinander([tmp_path / "a.wav", tmp_path / "a.wav"], tmp_path / "c.wav")
    assert (tmp_path / "c.wav").stat().st_size > 2 * 48000 * 4
    with pytest.raises(ValueError):
        aneinander([tmp_path / "a.wav", tmp_path / "b.wav"], tmp_path / "d.wav")


def test_auftrag_in_worten():
    w = {a.titel: a.text for a in beschreiben.umwandeln({"ziel": {"format": "mp3", "kbit": 64, "kanaele": 1}}, {"groesse": 503316})}
    assert w == {"Format": "MP3, 64 kbit/s, Mono", "Größe": "0,48 MB"}
