#!/usr/bin/env python3
"""Rahmen am Telefon prüfen, wie es das Ausrollen verlangt: Probebetrieb der App mit Beispieldaten gegen eine leere
Kellerwolke und eine nachgestellte Leitstelle, dann `tools/ansicht.sh <adresse> --rahmen`. Danach ist alles wieder weg.
Die Oberfläche muss gebaut sein (`npm run build`). Aufruf im Wurzelordner:

    ~/Entwicklung/Werkzeuge/Kellerwolke/tools/testinstanz.py --app Vertonung -- backend/.venv/bin/python tools/rahmen_pruefen.py
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from appkern.kellerwolke import Kellerwolke

WURZEL = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(WURZEL / "backend"), str(WURZEL / "tools")]

from app.main import app_bauen  # noqa: E402
from kellerwolke_schein import laufend  # noqa: E402
from tests.schein import ADRESSE, ScheinLeitstelle, Weiche, ton_stereo  # noqa: E402

UNTERTITEL = ("1\n00:00:01,000 --> 00:00:03,000\nHello everyone.\n\n2\n00:00:04,000 --> 00:00:07,000\nWelcome to the show.\n")


def pruefen(antwort: httpx.Response) -> dict:
    antwort.raise_for_status()
    return antwort.json()


async def film_ablegen(adresse: str, schluessel: str) -> str:
    kw = Kellerwolke(adresse, schluessel)
    try:
        ordner = await kw.ordner(f"{(await kw.ich()).zweig}/Beispiele")
        film = await kw.schreiben(f"{ordner.pfad}/Beispiel Film.wav", ton_stereo(12.0), inhaltstyp="audio/wav")
        await kw.begleiter_schreiben(film.id, "untertitel", ".srt", UNTERTITEL.encode(), nur_neu=True, inhaltstyp="application/x-subrip")
        return str(film.id)
    finally:
        await kw.schliessen()


def fuellen(app: httpx.Client, kw_adresse: str, schluessel: str) -> None:
    """Je Detailseite aus `frontend/ansicht.json` ein Beispiel: Plan vorlesen, Plan zeitgenau, Notiz."""
    pruefen(app.post("/api/v1/plaene", json={"art": "vorlesen", "name": "Beispiel Brief", "format": "mp3",
                                             "text": "Erster Satz des Briefs. Zweiter Satz, etwas länger als der erste."}))
    quelle = asyncio.run(film_ablegen(kw_adresse, schluessel))
    plan = pruefen(app.post("/api/v1/plaene", json={"art": "zeitgenau", "quelle_id": quelle, "ausgangssprache": "en"}))
    auftrag = pruefen(app.post(f"/api/v1/plaene/{plan['id']}/vertonen"))["id"]
    for _ in range(300):
        stand = pruefen(app.get(f"/api/v1/auftraege/{auftrag}"))
        if stand["zustand"] not in ("wartet", "laeuft"):
            break
        time.sleep(0.1)
    if stand["zustand"] != "fertig":
        raise RuntimeError(f"Beispielplan: {stand['zustand']}, {stand.get('fehler')}")
    pruefen(app.post("/api/v1/aufnahmen", params={"name": "Beispiel Notiz.wav"}, content=ton_stereo(4.0),
                     headers={"content-type": "audio/wav"}))


def main() -> int:
    kw_adresse, schluessel = os.environ["KELLERWOLKE_ADRESSE"], os.environ["KELLERWOLKE_SCHLUESSEL"]
    with tempfile.TemporaryDirectory(prefix="vertonung-probe-") as tmp:
        app = app_bauen(Path(tmp) / "daten", transport=Weiche(ScheinLeitstelle()))
        with laufend(app, 0) as adresse, httpx.Client(base_url=adresse, timeout=30) as c:
            pruefen(c.post("/api/v1/einrichtung", json={"kellerwolke_adresse": kw_adresse, "kellerwolke_schluessel": schluessel}))
            sitzung = pruefen(c.post("/api/v1/anmeldung", json={"kennung": os.environ["KELLERWOLKE_KENNUNG"],
                                                               "passwort": os.environ["KELLERWOLKE_PASSWORT"]}))
            c.headers["X-Kellerwolke-Sitzung"] = sitzung["token"]
            pruefen(c.post("/api/v1/adresse", json={"adresse": adresse}))
            pruefen(c.patch("/api/v1/einstellungen", json={"werte": {"leitstelle_adresse": ADRESSE, "leitstelle_schluessel": "ls_probe",
                                                                     "stimme_vorgabe": "serena"}}))
            fuellen(c, kw_adresse, schluessel)
            return subprocess.run([str(WURZEL / "tools/ansicht.sh"), adresse, "--rahmen", *sys.argv[1:]]).returncode


if __name__ == "__main__":
    sys.exit(main())
