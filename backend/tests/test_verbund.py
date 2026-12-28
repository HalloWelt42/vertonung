"""Verbund: Vertonung gegen die echte Kellerwolke (Entwicklungsinstanz) mit eigenem Testzugang (`backend/.env.test`,
Lehre 20) und nachgestellter Leitstelle (Prüfton). Geht nur Wege, die auch die Oberfläche geht: Stimme hochladen,
Vorlesen planen und vertonen (Ergebnis als MP3 neben dem Text), einen Satz ändern und nur ihn neu sprechen, Dialog mit
Klonstimme. Am Ende alles in den Papierkorb (Dateien vor Ordnern) und Aktionen zurückziehen."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from appkern.testen import aktionen_zurueckziehen, aufraeumen, hat_kellerwolke, werte
from appkern.ton import Ton

from app.main import app_bauen
from tests.schein import ADRESSE, ScheinLeitstelle, Weiche, ton, ton_stereo

W = werte(Path(__file__).resolve().parents[1] / ".env.test")
pytestmark = pytest.mark.skipif(not hat_kellerwolke(W), reason="kein eigener Testzugang eingerichtet (backend/.env.test)")


async def fertig(c: httpx.AsyncClient, h: dict, auftrag_id: str) -> dict:
    for _ in range(600):
        a = (await c.get(f"/api/v1/auftraege/{auftrag_id}", headers=h)).json()
        if a["zustand"] in ("fertig", "fehler", "abgebrochen"):
            assert a["zustand"] == "fertig", a.get("fehler")
            return a
        await asyncio.sleep(0.1)
    pytest.fail("Auftrag wurde nicht fertig")


async def test_ganzer_weg(tmp_path: Path):
    schein = ScheinLeitstelle()
    weiche = Weiche(schein)
    app = app_bauen(tmp_path / "daten", transport=weiche)
    g = app.state.geruest
    await g.starten()
    angelegt: list = []
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=60) as c:
            r = await c.post("/api/v1/einrichtung", json={"kellerwolke_adresse": W["KELLERWOLKE_ADRESSE"],
                                                          "kellerwolke_schluessel": W["KELLERWOLKE_SCHLUESSEL"]})
            assert r.status_code == 200, r.text
            r = await c.post("/api/v1/anmeldung", json={"kennung": W["KELLERWOLKE_KENNUNG"], "passwort": W["KELLERWOLKE_PASSWORT"]})
            h = {"X-Kellerwolke-Sitzung": r.json()["token"]}
            try:
                assert (await c.post("/api/v1/adresse", headers=h, json={"adresse": "http://t"})).status_code == 200
                r = await c.patch("/api/v1/einstellungen", headers=h, json={"werte": {
                    "leitstelle_adresse": ADRESSE, "leitstelle_schluessel": "ls_probe", "stimme_vorgabe": "serena"}})
                assert r.status_code == 200, r.text
                katalog = (await c.get("/api/v1/stimmen?bereich=katalog", headers=h)).json()
                assert [s["name"] for s in katalog] == ["serena", "aiden"]

                # Sprechen als Strom, angemeldet über die echte Kellerwolke
                r = await c.post("/api/v1/sprechen/strom", headers=h, json={"text": "Am 3. September um 14:30 Uhr. Gruß."})
                assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson"), r.text
                zeilen = [json.loads(z) for z in r.text.splitlines() if z.strip()]
                assert [z["art"] for z in zeilen] == ["satz", "satz", "ende"]
                assert zeilen[0]["gesprochen"] == "Am dritten September um vierzehn Uhr dreißig."

                # Stimme aus einer hochgeladenen Probe (6,5 s: bleibt ganz, der angegebene Text gilt)
                r = await c.post("/api/v1/stimmen?name=Probestimme Test&bereich=fremd&referenztext=Hallo", headers=h,
                                 content=ton(6.5, 180.0))
                assert r.status_code == 201, r.text
                stimme = r.json()
                angelegt.append(stimme["id"])
                assert stimme["bereich"] == "fremd" and 6.5 <= stimme["dauer_s"] <= 6.7
                assert stimme["id"] in [s["id"] for s in (await c.get("/api/v1/stimmen?bereich=fremd", headers=h)).json()]
                r = await c.post("/api/v1/stimmen?name=Zu kurz&bereich=fremd", headers=h, content=ton(2.0))
                assert r.status_code == 422

                # Vorlesen: Text anlegen, Plan, vertonen
                r = await c.post("/api/v1/plaene", headers=h, json={
                    "art": "vorlesen", "name": "Verbundtest Brief", "format": "mp3",
                    "text": "Erster Satz des Briefs. Zweiter Satz, etwas länger als der erste. Gruß."})
                assert r.status_code == 201, r.text
                p = r.json()
                angelegt.append(p["haupt_id"])
                assert [s["stand"] for s in p["staende"]] == ["offen"] * 3
                a = (await c.post(f"/api/v1/plaene/{p['id']}/vertonen", headers=h)).json()
                erg = (await fertig(c, h, a["id"]))["ergebnis"]
                assert erg["pfad"].endswith("Verbundtest Brief.sprache.mp3") and erg["dauer_s"] > 3
                p = (await c.get(f"/api/v1/plaene/{p['id']}", headers=h)).json()
                assert [s["stand"] for s in p["staende"]] == ["gesprochen"] * 3

                # einen Satz ändern: nur er wird neu gesprochen
                schein.aufrufe.clear()
                plan = p["plan"]
                plan["abschnitte"][2]["text"] = "Viele Grüße."
                r = await c.patch(f"/api/v1/plaene/{p['id']}", headers=h, json={"plan": plan, "stand": p["stand"]})
                assert r.status_code == 200 and [s["stand"] for s in r.json()["staende"]] == ["gesprochen", "gesprochen", "geaendert"]
                veraltet = await c.patch(f"/api/v1/plaene/{p['id']}", headers=h, json={"plan": plan, "stand": p["stand"]})
                assert veraltet.status_code == 409
                a = (await c.post(f"/api/v1/plaene/{p['id']}/vertonen", headers=h)).json()
                await fertig(c, h, a["id"])
                assert schein.aufrufe == [("serena", "Viele Grüße.")]

                # Dialog mit Klonstimme für eine Rolle
                r = await c.post("/api/v1/plaene", headers=h, json={
                    "art": "dialog", "name": "Verbundtest Szene", "text": "Mara: Hörst du das?\nJonas: Nur der Wind.",
                    "stimmen": {"Jonas": {"art": "klon", "knoten_id": stimme["id"]}}, "tempo": 1.1})
                assert r.status_code == 201, r.text
                d = r.json()
                assert [x["tempo"] for x in d["plan"]["rollen"]] == [1.1, 1.1]
                angelegt.append(d["haupt_id"])
                schein.aufrufe.clear()
                a = (await c.post(f"/api/v1/plaene/{d['id']}/vertonen", headers=h)).json()
                await fertig(c, h, a["id"])
                assert schein.aufrufe == [("serena", "Hörst du das?"), ("klon", "Nur der Wind.")]
                # Zeitgenau aus englischen Untertiteln neben einer Aufnahme (48 kHz Stereo): übersetzen, sprechen, wie die Quelle
                kw = g.kellerwolke
                zweig = (await kw.ich()).zweig
                proben = await kw.ordner(f"{zweig}/Proben Verbundtest")
                angelegt.append(proben.id)
                aufnahme = await kw.schreiben(f"{proben.pfad}/Verbundtest Show.wav", ton_stereo(12.0), inhaltstyp="audio/wav")
                angelegt.append(aufnahme.id)
                srt = ("1\n00:00:01,000 --> 00:00:03,000\nHello everyone.\n\n2\n00:00:04,000 --> 00:00:07,000\n"
                       "Welcome to the show about rent.\n")
                await kw.begleiter_schreiben(aufnahme.id, "untertitel", ".srt", srt.encode(), nur_neu=True, inhaltstyp="application/x-subrip")
                q = (await c.get(f"/api/v1/quelle/{aufnahme.id}", headers=h)).json()
                assert q["art"] == "medium" and q["abschnitte"] == 2 and q["textquelle"].endswith(".srt")
                r = await c.post("/api/v1/plaene", headers=h, json={"art": "zeitgenau", "quelle_id": str(aufnahme.id), "ausgangssprache": "en"})
                assert r.status_code == 201, r.text
                z = r.json()
                assert z["plan"]["ausgangssprache"] == "en" and z["plan"]["abschnitte"][0]["original"] == "Hello everyone."
                schein.rest = ton_stereo(12.0)                      # Musik und Geräusche bleiben unter der Stimme
                a = (await c.post(f"/api/v1/plaene/{z['id']}/vertonen", headers=h)).json()
                erg = (await fertig(c, h, a["id"]))["ergebnis"]
                assert erg["pfad"].endswith("Verbundtest Show.sprache.wav") and schein.uebersetzt == 2
                assert schein.modelle and set(schein.modelle) == {"qwen/qwen3-next-80b"}   # immer ein Modell, die Vorgabe
                z = (await c.get(f"/api/v1/plaene/{z['id']}", headers=h)).json()
                assert [x["text"] for x in z["plan"]["abschnitte"]] == ["DE: Hello everyone.", "DE: Welcome to the show about rent."]
                assert [x["stand"] for x in z["staende"]] == ["gesprochen", "gesprochen"]
                wav = await c.get(f"/api/v1/inhalt/plaene/{z['id']}/ergebnis", headers=h)
                datei = tmp_path / "zeitgenau.wav"
                datei.write_bytes(wav.content)
                e = await Ton().eigenschaften(datei)
                assert (e.rate, e.kanaele) == (48000, 2) and e.dauer_s >= 12.0
                werte = await Ton().lesen(datei, 48000, beginn=10.0, ende=11.0)
                assert schein.entfernt == 1 and abs(werte).max() > 0.1          # nach dem letzten Satz klingt der Hintergrund weiter
                schein.entfernt_nicht = True                                    # ab hier fällt der Dienst aus: es bleibt die Stimme allein

                # Dienst für andere Apps: Aufnahme mit englischen Segmenten zweier Sprecher, Ergebnis als M4A wie die Quelle
                segmente = [{"start": 0.5, "ende": 2.5, "text": "Good evening.", "sprecher": "Host"},
                            {"start": 3.0, "ende": 6.0, "text": "Thanks for having me.", "sprecher": "Gast"}]
                r = await c.post("/api/v1/dienst/vertonen", headers=h,
                                 files={"datei": ("Dienst Probe.wav", ton_stereo(10.0), "audio/wav")},
                                 data={"name": "Verbundtest Dienst", "ausgangssprache": "en", "sprache": "de", "format": "m4a",
                                       "segmente": json.dumps(segmente), "stimme": json.dumps({"art": "katalog", "name": "aiden"}),
                                       "bezug": "video-1", "behalten": "false"})
                assert r.status_code == 201, r.text
                dienst_auftrag = r.json()["id"]
                dienst = (await fertig(c, h, dienst_auftrag))["ergebnis"]
                assert (dienst["sprache"], dienst["ausgangssprache"]) == ("de", "en")
                assert dienst["hintergrund"] is False and dienst["fassung"]    # der Dienst dafür war aus
                zs = await c.get(f"/api/v1/dienst/{dienst_auftrag}/zeitachse", headers=h)
                assert zs.status_code == 200 and len(zs.json()["saetze"]) == 2 and max(zs.json()["original"]) > 0
                r = await c.get(f"/api/v1/dienst/{dienst_auftrag}/zeitachse?bekannt={zs.json()['revision']}", headers=h)
                assert r.status_code == 304
                assert schein.gehoert >= 2                                    # jeder neu gesprochene Abschnitt zurückgehört
                dp = (await c.get(f"/api/v1/plaene/{dienst['plan_id']}", headers=h)).json()
                angelegt.append(dp["haupt_id"])
                angelegt.append((await kw.pfad(f"{zweig}/Dienst")).id)
                assert [x["text"] for x in dp["plan"]["abschnitte"]] == ["DE: Good evening.", "DE: Thanks for having me."]
                assert [x["name"] for x in dp["plan"]["rollen"]] == ["Host", "Gast"] and dp["haupt_pfad"].endswith("Dienst/Direkt/Verbundtest Dienst.wav")
                m4a = await c.get(f"/api/v1/inhalt/plaene/{dienst['plan_id']}/ergebnis", headers=h)
                datei = tmp_path / "dienst.m4a"
                datei.write_bytes(m4a.content)
                e = await Ton().eigenschaften(datei)
                assert (e.rate, e.kanaele, e.kodierung) == (48000, 2, "aac") and e.dauer_s >= 10.0
                assert schein.entfernt == 2
                assert m4a.content.index(b"moov") < m4a.content.index(b"mdat")      # Inhaltsverzeichnis vorn
                # die Texte: Segmente kamen vom Sender (kein Transkript zurück), der Text der Tonspur an seinen Zeiten
                t = (await c.get(f"/api/v1/dienst/{dienst_auftrag}/texte", headers=h)).json()
                assert t["transkript"] is None and t["uebersetzung"]["sprache"] == "de"
                ue = t["uebersetzung"]["segmente"]
                assert [x["text"] for x in ue] == ["DE: Good evening.", "DE: Thanks for having me."]
                assert ue[0]["start"] == pytest.approx(0.5, abs=0.01) and ue[0]["ende"] > ue[0]["start"]
                assert ue[1]["start"] >= ue[0]["ende"] and [x["sprecher"] for x in ue] == ["Host", "Gast"]
                # der Sender wollte nicht behalten: nach dem Abholen liegt alles im Papierkorb, Plan und Eintrag sind weg
                r = await c.post(f"/api/v1/dienst/{dienst_auftrag}/abgeholt", headers=h)
                assert r.status_code == 200 and r.json() == {"behalten": False}
                angelegt.remove(dp["haupt_id"])
                assert (await c.get(f"/api/v1/plaene/{dienst['plan_id']}", headers=h)).status_code == 404
                assert (await c.post(f"/api/v1/dienst/{dienst_auftrag}/abgeholt", headers=h)).status_code == 404

                v = (await c.get("/api/v1/plaene", headers=h)).json()
                assert {"Verbundtest Brief", "Verbundtest Szene"} <= {e["name"] for e in v["eintraege"]}
                ton_ergebnis = await c.get(f"/api/v1/inhalt/plaene/{d['id']}/ergebnis", headers=h)
                assert ton_ergebnis.status_code == 200 and ton_ergebnis.headers["content-type"].startswith("audio/mpeg")

                # Die Liste (TV-29): Größe des Ergebnisses, Zeitachse mit Hintergrund, Löschen räumt Plan und Ton weg
                li = {e["name"]: e for e in (await c.get("/api/v1/vertonungen", headers=h)).json()["eintraege"]}
                assert li["Verbundtest Szene"]["zustand"] == "neu" and li["Verbundtest Szene"]["groesse"] == len(ton_ergebnis.content)
                show = li["Verbundtest Show"]
                za = (await c.get(f"/api/v1/vertonungen/{show['id']}/zeitachse", headers=h)).json()
                assert max(za["original"]) > 0 and max(za["hintergrund"]) > 0 and max(za["deutsch"]) > 0 and za["ergebnis"]
                weg = [li["Verbundtest Szene"]["id"], show["id"]]
                r = (await c.post("/api/v1/vertonungen/loeschen", headers=h, json={"ids": weg})).json()
                assert sorted(r["ids"]) == sorted(weg) and r["misslungen"] == []
                li = {e["name"] for e in (await c.get("/api/v1/vertonungen", headers=h)).json()["eintraege"]}
                assert "Verbundtest Szene" not in li and "Verbundtest Show" not in li and "Verbundtest Brief" in li
                angelegt.remove(d["haupt_id"])                                  # selbst angelegter Text ging mit
                assert {k.name for k in await kw.kinder(proben.id)} == {"Verbundtest Show.wav", "Verbundtest Show.srt"}
            finally:
                await c.post("/api/v1/anmeldung/abmelden", headers=h)
    finally:
        if angelegt and g.kellerwolke is not None:
            assert await aufraeumen(g.kellerwolke, angelegt) == []
        await g.stoppen()
        await weiche.aclose()
        await aktionen_zurueckziehen(W["KELLERWOLKE_ADRESSE"], W["KELLERWOLKE_SCHLUESSEL"])
