"""Musik und Geräusche behalten (TV-25): der Rest kommt vom Dienst, liegt im Zwischenspeicher des Plans und wird unter die
neue Stimme gemischt; der Tondienst rechnet echt, Kellerwolke und Trenndienst sind nachgestellt."""

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import numpy as np
import pytest

from appkern.leitstelle import Leitstelle, LeitstellenFehler
from appkern.ton import Ton, TonHier, Tonformat

from app import hintergrund
from app.geduld import Geduld
from schein import ADRESSE, ScheinLeitstelle, ton, ton_stereo

ZIEL = Tonformat(rate=48000, kanaele=2, kodierung="pcm_s16le")


class Wolke:
    def __init__(self) -> None:
        self.etag, self.geholt = "a", 0

    async def knoten(self, _id):
        return SimpleNamespace(name="Show.wav", etag=self.etag, groesse=1)

    async def herunterladen(self, _id, ziel: Path):
        self.geholt += 1
        ziel.write_bytes(ton_stereo(1.0))


@pytest.fixture
async def dienst(tmp_path):
    schein, wolke = ScheinLeitstelle(), Wolke()
    client = httpx.AsyncClient(transport=httpx.MockTransport(schein))
    ls = Leitstelle(ADRESSE, "probe", "Probe", client=client)
    arbeit = tmp_path / "arbeit"
    arbeit.mkdir()

    async def abtrennen(name: str = "klangwerk-stimme-entfernen"):
        return await hintergrund.abtrennen(ls, wolke, uuid4(), name, tmp_path / "speicher", arbeit, Geduld(), titel="Probe")
    yield SimpleNamespace(schein=schein, wolke=wolke, abtrennen=abtrennen, arbeit=arbeit)
    await client.aclose()


async def staerke(datei: Path, frequenz: int, sekunde: int) -> float:
    """Wie stark ein Ton in dieser Sekunde links klingt (Spitze seiner Schwingung)."""
    w = np.concatenate([b async for b in Ton().bloecke(datei, 48000, kanaele=2)])[::2]
    return float(abs(np.fft.rfft(w[sekunde * 48000:(sekunde + 1) * 48000])[frequenz]) / 24000)


async def test_rest_kommt_einmal_und_gilt_bis_die_aufnahme_wechselt(dienst):
    dienst.schein.rest = ton_stereo(3.0)
    h, datei = await dienst.abtrennen()
    assert h.hoerbar and datei.read_bytes() == dienst.schein.rest and not list(dienst.arbeit.iterdir())
    await dienst.abtrennen()
    assert dienst.schein.entfernt == 1 and dienst.wolke.geholt == 1
    dienst.wolke.etag = "b"
    await dienst.abtrennen()
    await dienst.abtrennen("anderer-dienst")
    assert dienst.schein.entfernt == 3


async def test_ohne_hoerbaren_rest_bleibt_die_stimme_allein(dienst, tmp_path):
    h, datei = await dienst.abtrennen()
    assert not h.hoerbar and not datei.exists()
    await dienst.abtrennen()
    assert dienst.schein.entfernt == 1
    stimme = tmp_path / "s.wav"
    stimme.write_bytes(ton(2.0))
    ziel = tmp_path / "z.wav"
    assert await hintergrund.unterlegen(TonHier(), stimme, (h, datei), ziel, ZIEL, SimpleNamespace(hintergrund_leiser_db=6), titel="") is None
    e = await Ton().eigenschaften(ziel)
    assert (e.rate, e.kanaele) == (48000, 2) and e.dauer_s == pytest.approx(2.0, abs=0.01)


async def test_stimme_liegt_ueber_dem_rest(dienst, tmp_path):
    dienst.schein.rest = ton_stereo(5.0)
    teil = await dienst.abtrennen()
    stimme = tmp_path / "s.wav"
    stimme.write_bytes(ton(2.0))
    g = await hintergrund.unterlegen(TonHier(), stimme, teil, tmp_path / "z.wav", ZIEL, SimpleNamespace(hintergrund_leiser_db=6), titel="")
    assert g.datei.dauer_s == pytest.approx(5.0, abs=0.01) and len(g.wellenform) == hintergrund.WELLENFORM
    ziel = tmp_path / "z.wav"                       # Stimme 220 Hz bis Sekunde 2, Rest 150 Hz (Spitze 0,2) durchgehend
    assert await staerke(ziel, 220, 1) == pytest.approx(0.1 * np.sqrt(2), abs=0.01) and await staerke(ziel, 220, 3) < 0.005
    assert await staerke(ziel, 150, 0) == pytest.approx(0.1, abs=0.01) and await staerke(ziel, 150, 3) == pytest.approx(0.2, abs=0.01)


async def test_ausfall_hinterlaesst_keinen_beleg(dienst):
    dienst.schein.entfernt_nicht = True
    with pytest.raises(LeitstellenFehler):
        await dienst.abtrennen()
    assert not list(dienst.arbeit.iterdir())
    dienst.schein.entfernt_nicht, dienst.schein.rest = False, ton_stereo(1.0)
    assert (await dienst.abtrennen())[0].hoerbar
