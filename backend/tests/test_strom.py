"""Sprechen als Strom (`POST /api/v1/sprechen/strom`): Satz für Satz als NDJSON mit Lage im Eingabetext, Sprechfassung
und Ton; Fehler mitten im Strom als letzte Zeile; Abbruch des Kunden beendet die Arbeit; Stimmprüfung vor dem Strom.
Gegen eine nachgestellte Kellerwolke und Leitstelle (Prüfton) mit echtem Tondienst."""

import asyncio
import base64
import io
import json
import wave
from pathlib import Path

import httpx
import pytest

from app.main import app_bauen
from app.modell.sprechen import StromEnde, StromFehler, StromSatz, StromSatzende, StromStueck
from app.saetze import saetze
from app.teile import KeinRechtAufStimme
from tests.schein import ADRESSE, ScheinLeitstelle, Weiche, ton
from tests.test_app import kellerwolke

EINGABE = "Am 3. September  kostet es 13.439,16 €.\nDas ist z. B. viel!\n\nUm 14:30 Uhr geht es weiter."
SITZUNG = {"X-Kellerwolke-Sitzung": "t1"}


def test_saetze_kennen_ihre_lage():
    text = "  Erster Satz,\r\n  über zwei Zeilen.  Zweiter!\n\n\n Dritter im 3. Stock. Vierter am 5. Mai."
    s = saetze(text)
    assert [x.text for x in s] == ["Erster Satz, über zwei Zeilen.", "Zweiter!", "Dritter im 3. Stock.", "Vierter am 5. Mai."]
    for x in s:
        assert " ".join(text[x.von:x.bis].split()) == x.text
    assert [x.absatz_ende for x in s] == [False, True, False, True]


@pytest.fixture
async def umgebung(tmp_path: Path):
    schein = ScheinLeitstelle()
    app = app_bauen(tmp_path / "daten", transport=Weiche(schein, andere=httpx.MockTransport(kellerwolke)))
    await app.state.geruest.starten()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=60) as c:
        await c.post("/api/v1/einrichtung", json={"kellerwolke_adresse": "http://kw.test", "kellerwolke_schluessel": "kw_app_x"})
        await c.post("/api/v1/anmeldung", json={"kennung": "probe", "passwort": "geheim"})
        r = await c.patch("/api/v1/einstellungen", headers=SITZUNG, json={"werte": {
            "leitstelle_adresse": ADRESSE, "leitstelle_schluessel": "ls_probe"}})
        assert r.status_code == 200, r.text
        yield app, c, schein
    await app.state.geruest.stoppen()


def zeilen(antwort: httpx.Response) -> list[dict]:
    assert antwort.status_code == 200, antwort.text
    assert antwort.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(z) for z in antwort.text.splitlines() if z.strip()]


async def test_strom_satz_fuer_satz(umgebung):
    _, c, schein = umgebung
    z = zeilen(await c.post("/api/v1/sprechen/strom", headers=SITZUNG, json={"text": EINGABE}))
    assert [x["art"] for x in z] == ["satz", "satz", "satz", "ende"]
    saetze_ = [StromSatz.model_validate(x) for x in z[:-1]]
    assert [s.nr for s in saetze_] == [0, 1, 2]
    for s in saetze_:
        assert s.text == EINGABE[s.von_zeichen:s.bis_zeichen]
    assert saetze_[0].text == "Am 3. September  kostet es 13.439,16 €."
    assert saetze_[0].gesprochen == "Am dritten September kostet es dreizehntausendvierhundertneununddreißig Euro sechzehn."
    assert saetze_[1].gesprochen == "Das ist zum Beispiel viel!"
    assert saetze_[2].gesprochen == "Um vierzehn Uhr dreißig geht es weiter."
    assert [t for _, t in schein.aufrufe] == [s.gesprochen for s in saetze_]   # gesprochen wird die Sprechfassung
    for s in saetze_:
        with wave.open(io.BytesIO(base64.b64decode(s.ton))) as w:
            assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (24000, 1, 2)
            assert abs(w.getnframes() / 24000 * 1000 - s.dauer_ms) <= 2
    ende = StromEnde.model_validate(z[-1])
    assert ende.saetze == 3 and ende.dauer_ms == sum(s.dauer_ms for s in saetze_)


async def test_strom_ohne_ausschreiben_und_mit_satzzeichen(umgebung):
    _, c, schein = umgebung
    z = zeilen(await c.post("/api/v1/sprechen/strom", headers=SITZUNG,
                            json={"text": "Es kostet 5 €. ...", "ausschreiben": False}))
    assert [x["art"] for x in z] == ["satz", "ende"]          # nur Satzzeichen wird nicht gesprochen
    assert z[0]["gesprochen"] == z[0]["text"] == "Es kostet 5 €."
    assert [t for _, t in schein.aufrufe] == ["Es kostet 5 €."]


async def test_fehler_mitten_im_strom(umgebung):
    _, c, schein = umgebung
    schein.scheitern_bei = "Zweiter"
    z = zeilen(await c.post("/api/v1/sprechen/strom", headers=SITZUNG,
                            json={"text": "Erster Satz. Zweiter Satz. Dritter Satz."}))
    assert [x["art"] for x in z] == ["satz", "fehler"]
    assert StromFehler.model_validate(z[-1]).meldung
    assert not any("Dritter" in t for _, t in schein.aufrufe)  # nach dem Fehler nichts mehr


async def test_stimme_wird_vor_dem_strom_geprueft(umgebung, monkeypatch):
    app, c, schein = umgebung

    async def verboten(wahl, konto):
        raise KeinRechtAufStimme("Private Stimmen sind dieser App nicht erlaubt")
    monkeypatch.setattr(app.state.teile, "stimme_pruefen", verboten)
    r = await c.post("/api/v1/sprechen/strom", headers=SITZUNG, json={"text": "Hallo."})
    assert r.status_code == 403 and schein.aufrufe == []
    assert (await c.post("/api/v1/sprechen/strom", json={"text": "Hallo."})).status_code == 401
    assert (await c.post("/api/v1/sprechen/strom", headers=SITZUNG, json={"text": "x" * 8001})).status_code == 422


async def test_sprechen_schreibt_aus(umgebung):
    _, c, schein = umgebung
    r = await c.post("/api/v1/sprechen", headers=SITZUNG, json={"text": "Nr. 5 kommt um 9 Uhr."})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert [t for _, t in schein.aufrufe] == ["Nummer fünf kommt um neun Uhr."]


async def test_abbruch_beendet_die_arbeit(umgebung):
    """Der Kunde geht nach dem ersten Satz: kein weiterer Satz geht an den Sprechdienst als der, der gerade läuft."""
    app, _, schein = umgebung
    text = " ".join(f"Satz Nummer {i} mit etwas Text." for i in range(1, 7))
    erster = asyncio.Event()
    gesendet: list[bytes] = []
    koerper = json.dumps({"text": text}).encode()
    eingang = iter([{"type": "http.request", "body": koerper, "more_body": False}])

    async def receive():
        try:
            return next(eingang)
        except StopIteration:
            await erster.wait()
            return {"type": "http.disconnect"}

    async def send(nachricht):
        if nachricht["type"] == "http.response.body" and nachricht.get("body"):
            gesendet.append(nachricht["body"])
            erster.set()

    scope = {"type": "http", "method": "POST", "path": "/api/v1/sprechen/strom", "raw_path": b"/api/v1/sprechen/strom",
             "query_string": b"", "headers": [(b"content-type", b"application/json"), (b"x-kellerwolke-sitzung", b"t1"),
                                              (b"host", b"t")],
             "scheme": "http", "server": ("t", 80), "client": ("127.0.0.1", 1), "http_version": "1.1", "root_path": ""}
    await asyncio.wait_for(app(scope, receive, send), 60)
    arten = [json.loads(z)["art"] for z in b"".join(gesendet).splitlines() if z.strip()]
    assert arten[0] == "satz" and "ende" not in arten
    await asyncio.sleep(0.5)                                   # nichts läuft im Hintergrund weiter
    assert 1 <= len(schein.aufrufe) <= 2, schein.aufrufe
    assert not list((app.state.teile.arbeit).glob("sprechen-*"))   # Arbeitsordner weg


def werte(ton: str) -> bytes:
    with wave.open(io.BytesIO(base64.b64decode(ton))) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (24000, 1, 2)
        return w.readframes(w.getnframes())


async def test_laufender_ton(umgebung):
    _, c, schein = umgebung
    z = zeilen(await c.post("/api/v1/sprechen/strom", headers=SITZUNG, json={"text": EINGABE, "laufend": True}))
    arten = [x["art"] for x in z]
    assert arten[0] == "stueck" and arten[-1] == "ende" and arten.count("satzende") == 3 and "satz" not in arten
    enden = [StromSatzende.model_validate(x) for x in z if x["art"] == "satzende"]
    for e in enden:
        teile = [StromStueck.model_validate(x) for x in z if x["art"] == "stueck" and x["nr"] == e.nr]
        assert len(teile) > 1 and e.text == EINGABE[e.von_zeichen:e.bis_zeichen]
        ganz = b"".join(werte(t.ton) for t in teile)
        assert round(len(ganz) / 48) == e.dauer_ms and ganz == ton(max(0.4, len(e.gesprochen) / 15))[44:]   # kein Wert verloren
    assert StromEnde.model_validate(z[-1]).dauer_ms == sum(e.dauer_ms for e in enden)
    assert schein.dateien == {} and not any("clone" in d for d in schein.dienste)


async def test_laufend_geht_nicht_dann_am_stueck(umgebung):
    _, c, schein = umgebung
    schein.kann_laufend = False
    z = zeilen(await c.post("/api/v1/sprechen/strom", headers=SITZUNG, json={"text": "Erster Satz. Zweiter Satz.", "laufend": True}))
    assert [x["art"] for x in z] == ["satz", "satz", "ende"] and [x["nr"] for x in z[:2]] == [0, 1]
    schein.kann_laufend = True                               # anderes Tempo setzt erst die Tonarbeit um
    z = zeilen(await c.post("/api/v1/sprechen/strom", headers=SITZUNG, json={"text": "Erster Satz.", "laufend": True, "tempo": 1.2}))
    assert [x["art"] for x in z] == ["satz", "ende"] and schein.stroeme == {}


async def test_klonstimme_laufend_nimmt_den_schnellen_dienst(tmp_path: Path):
    from appkern.leitstelle import Leitstelle

    from app.sprechen import Dienstnamen, Klonstimme, Sprechdienst
    schein = ScheinLeitstelle()
    async with httpx.AsyncClient(transport=Weiche(schein)) as http:
        ls = Leitstelle(ADRESSE, "ls_probe", "Vertonung", client=http)
        dienst = Sprechdienst(lambda: ls, lambda: Dienstnamen("fest", "klon", "klon-8bit"))
        probe = tmp_path / "probe.wav"
        probe.write_bytes(ton(1.0))
        teile = [w async for w in dienst.laufend("Guten Tag.", Klonstimme(probe, "Text der Probe"), "de")]
        assert len(b"".join(teile)) == 2 * int(24000 * len("Guten Tag.") / 15) and all(len(w) % 2 == 0 for w in teile)
        await dienst.sprechen("Guten Tag.", Klonstimme(probe, "Text der Probe"), "de", 1.0, tmp_path / "ziel.wav")
    assert schein.dienste == ["klon-8bit", "klon"]


def test_saetze_ohne_leerraum_chinesisch_und_japanisch():
    from app.saetze import GRENZE, saetze, stuecke
    punkt, komma, zu = chr(0x3002), chr(0xFF0C), chr(0x300D)
    text = f"\u6728\u5076{punkt}\u5386\u53f2{zu}\u6545\u4e8b{punkt}{zu}\u5f00\u59cb"
    aus = saetze(text)
    assert [text[x.von:x.bis] for x in aus] == [f"\u6728\u5076{punkt}", f"\u5386\u53f2{zu}\u6545\u4e8b{punkt}{zu}", "\u5f00\u59cb"]
    lang = (("\u6728" * 30) + komma) * 10
    teile = stuecke(lang)
    assert all(len(t) <= GRENZE for t in teile) and "".join(teile).replace(" ", "") == lang
    assert all(t.endswith(komma) for t in teile)          # geteilt am Komma, nicht mitten im Wort


def test_sprachen_des_sprechmodells():
    from app.sprechen import SPRACHNAMEN
    assert set(SPRACHNAMEN) == {"de", "en", "fr", "es", "it", "pt", "ru", "zh", "ja", "ko"}
