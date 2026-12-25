"""Nach einem Neustart des Rechners kommt die App oft vor der Kellerwolke hoch und kennt ihren Besitzer nicht. Sobald
die Kellerwolke antwortet, holt sie ihn mit der ersten Anfrage einer anderen App nach (NETZ-48); vorher bekam jede App
401, bis ein Mensch die App öffnete oder neu startete."""

from pathlib import Path

import httpx

from app.main import app_bauen

SCHLUESSEL = {"kw_app_eigen": "Transkription", "kw_app_andere": "Andere"}


async def test_start_ohne_kellerwolke_weist_apps_nicht_dauerhaft_ab(tmp_path: Path):
    weg = False

    def kellerwolke(anfrage: httpx.Request) -> httpx.Response:
        if weg:
            raise httpx.ConnectError("Kellerwolke noch nicht da")
        if anfrage.url.path == "/api/v1/ablage/ich":
            app = SCHLUESSEL.get(anfrage.headers.get("authorization", "").removeprefix("Bearer "))
            if app is None:
                return httpx.Response(401, json={"detail": "App-Schlüssel unbekannt"})
            return httpx.Response(200, json={"app": app, "konto": "probe", "rechte": []})
        return httpx.Response(404, json={"detail": "nicht da"})

    def bauen():
        app = app_bauen(tmp_path / "daten", transport=httpx.MockTransport(kellerwolke))
        return app, httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")

    app, client = bauen()
    await app.state.geruest.starten()
    async with client:
        await client.post("/api/v1/einrichtung", json={"kellerwolke_adresse": "http://kw.test", "kellerwolke_schluessel": "kw_app_eigen"})
    await app.state.geruest.stoppen()

    weg = True
    app, client = bauen()
    await app.state.geruest.starten()
    try:
        async with client:
            andere = {"Authorization": "Bearer kw_app_andere"}
            assert (await client.get("/api/v1/app")).json()["besitzer"] is None
            assert (await client.get("/api/v1/verbindungen", headers=andere)).status_code in (401, 503)
            weg = False
            assert (await client.get("/api/v1/verbindungen", headers=andere)).status_code == 200
            assert (await client.get("/api/v1/app")).json()["besitzer"] == "probe"
            assert (await client.get("/api/v1/verbindungen", headers={"Authorization": "Bearer kw_app_fremd"})).status_code == 401
    finally:
        await app.state.geruest.stoppen()
