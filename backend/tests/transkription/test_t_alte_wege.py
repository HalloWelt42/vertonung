"""Verweise auf die frühere App Transkription führen in die Notizen (HELF-657)"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.transkription.api import alte_wege


@pytest.mark.parametrize("alt, neu", [
    ("/transkripte", "/notizen"),
    ("/transkripte/abc", "/notizen/transkript/abc"),
    ("/transkripte/abc/75", "/notizen/transkript/abc/75"),
    ("/transkripte/abc/anfrage/def", "/notizen/transkript/abc/anfrage/def"),
    ("/aufnahmen", "/notizen"),
    ("/aufnahmen/abc", "/notizen/aufnahme/abc"),
    ("/sprecher", "/notizen/sprecher"),
    ("/woerterbuch", "/notizen/woerterbuch"),
])
def test_alte_seitenwege(alt, neu):
    app = FastAPI()
    app.include_router(alte_wege.router())
    r = TestClient(app).get(alt, follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == neu
