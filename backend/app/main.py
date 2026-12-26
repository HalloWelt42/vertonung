"""Vertonung: macht aus Text Sprache. Backend auf dem Gerüst des Appkerns.

    uvicorn app.main:app --port 8641

Daten (SQLite, Zwischenspeicher der Abschnitte, Referenzen) liegen in `daten/`, zum Entwickeln mit `VERTONUNG_DATEN`
woanders.
"""

import os
from pathlib import Path

import httpx
from fastapi import FastAPI

from appkern.app import Geruest

from . import api
from .arten import ANGEBOTE, GLEICHZEITIG, arten
from .einstellungen import AppEinstellungen
from .fassung import FASSUNG, WURZEL
from .teile import Teile
from .transkription import arten as transkription


def app_bauen(daten: Path, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """`transport` nur für Tests (Kellerwolke und Leitstelle nachgestellt)."""
    geruest = Geruest(name="Vertonung", kennung="vertonung", rolle="macht aus Text Sprache und aus Sprache Text", symbol="fa-microphone",
                      symbolbild="/symbol-frei.svg", fassung=FASSUNG, daten=daten, einstellungen=AppEinstellungen,
                      oberflaeche=WURZEL / "frontend" / "dist", transport=transport, gleichzeitig=GLEICHZEITIG,
                      angebote=[*ANGEBOTE, *transkription.ANGEBOTE])
    teile = Teile(geruest)
    geruest.begleiter_anmelden(teile, teile.transkription, teile.transkription.abgleich, teile.transkription.stuecke)
    geruest.auftraege.anmelden(*arten(teile), *transkription.arten(teile.transkription))
    app = geruest.fastapi()
    app.state.geruest = geruest
    app.state.teile = teile
    api.einbinden(app, teile)
    geruest.oberflaeche_ausliefern(app)
    return app


def daten_ordner() -> Path:
    """Wo die App ihre Daten hält: `VERTONUNG_DATEN` (im Container /app/daten), sonst daten/ im Repo."""
    return Path(os.environ.get("VERTONUNG_DATEN") or WURZEL / "daten")


app = app_bauen(daten_ordner())
