"""Kellerwolke zum Schein: die Ablage-Schnittstelle im Speicher, für den Verbundtest und zum Vorführen der Oberfläche
ohne echte Daten. Ordner, Dateien mit Versionen und Stand, Begleiter ziehen mit, Papierkorb, Felder, Journal und
Ereignisstrom verhalten sich wie im Vertrag des Appkerns (`appkern.kellerwolke`).

    backend/.venv/bin/python tools/kellerwolke_schein.py --port 8697

Anmelden mit beliebigem Namen und Kennwort; jeder App-Schlüssel `kw_app_<name>` gehört zur App <Name>."""

from __future__ import annotations

import argparse
import asyncio
import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse

NUTZER = {"id": str(uuid5(NAMESPACE_URL, "probe")), "name": "admin", "rolle": "admin", "aktiv": True}


def _jetzt() -> str:
    return datetime.now(UTC).isoformat()


class Speicher:
    """Alle Knoten in einer Tabelle; der Pfad ergibt sich aus den Eltern."""

    def __init__(self) -> None:
        self.knoten: dict[str, dict] = {}
        self.versionen: dict[str, list[tuple[str, bytes, str]]] = {}
        self.papierkorb: dict[str, dict] = {}
        self.journal: list[dict] = []

    def pfad(self, k: dict) -> str:
        teile = [k["name"]]
        while k["parent_id"]:
            k = self.knoten.get(k["parent_id"]) or self.papierkorb[k["parent_id"]]
            teile.append(k["name"])
        return "/".join(reversed(teile))

    def aus(self, k: dict) -> dict:
        return {**k, "pfad": self.pfad(k), "recht": "schreiben"}

    def melden(self, k: dict, typ: str) -> None:
        self.journal.append({"seq": len(self.journal) + 1, "knoten_id": k["id"], "typ": typ, "zeit": _jetzt(),
                             "pfade": self.pfad(k)})

    def holen(self, kennung: str) -> dict:
        if kennung not in self.knoten:
            raise HTTPException(404, "Nicht gefunden")
        return self.knoten[kennung]

    def kinder(self, eltern: str | None) -> list[dict]:
        darin = [k for k in self.knoten.values() if k["parent_id"] == eltern]
        return sorted(darin, key=lambda k: (k["typ"] != "ordner", k["name"].lower()))

    def finden(self, pfad: str) -> dict | None:
        k, eltern = None, None
        for teil in pfad.strip("/").split("/"):
            k = next((x for x in self.knoten.values() if x["parent_id"] == eltern and x["name"] == teil), None)
            if k is None:
                return None
            eltern = k["id"]
        return k

    def neu(self, name: str, eltern: str | None, typ: str, **angaben) -> dict:
        zeit = _jetzt()
        k = {"id": str(uuid4()), "parent_id": eltern, "name": name, "typ": typ, "felder": {}, "erstellt_am": zeit,
             "geaendert_am": zeit, "etag": None, "groesse": None, "inhaltstyp": None, "haupt_id": None, "rolle": None, **angaben}
        self.knoten[k["id"]] = k
        self.melden(k, "angelegt")
        return k

    def ordner(self, pfad: str) -> dict:
        k, bisher = None, []
        for teil in pfad.strip("/").split("/"):
            bisher.append(teil)
            k = self.finden("/".join(bisher)) or self.neu(teil, k["id"] if k else None, "ordner")
        return k

    def inhalt(self, k: dict, daten: bytes) -> dict:
        stand = str(uuid4())
        self.versionen.setdefault(k["id"], []).append((stand, daten, _jetzt()))
        k.update(etag=stand, groesse=len(daten), geaendert_am=_jetzt())
        self.melden(k, "geaendert")
        return k

    def begleiter(self, haupt: str) -> list[dict]:
        return [k for k in self.knoten.values() if k["haupt_id"] == haupt]

    def darunter(self, k: dict) -> list[dict]:
        """Der Knoten mit seinen Begleitern und allem, was in ihm liegt."""
        aus = [k, *self.begleiter(k["id"])]
        for kind in self.kinder(k["id"]):
            aus += [x for x in self.darunter(kind) if x not in aus]
        return aus


def _stamm(name: str) -> str:
    return name.rpartition(".")[0] or name


def app_bauen(s: Speicher | None = None) -> FastAPI:
    s = s or Speicher()
    app = FastAPI()
    app.state.speicher = s
    A = "/api/v1/ablage"

    def pruefen(k: dict | None, request: Request) -> None:
        """Bedingungen beim Schreiben: nur neu, nur mit dem gelesenen Stand."""
        stand = request.headers.get("if-match", "").strip('"')
        if request.headers.get("if-none-match") == "*" and k is not None:
            raise HTTPException(412, "Gibt es schon")
        if stand and (k is None or k["etag"] != stand):
            raise HTTPException(412, "Inzwischen geändert")
        if k is not None and not stand:
            raise HTTPException(428, "Stand fehlt")

    @app.get(f"{A}/ich")
    async def ich(request: Request):
        name = request.headers.get("authorization", "").removeprefix("Bearer kw_app_").capitalize()
        zweig = s.ordner(f"Apps/{name}")
        return {"app": name, "konto": NUTZER["name"], "konto_id": NUTZER["id"],
                "rechte": [{"knoten_id": zweig["id"], "pfad": f"Apps/{name}", "recht": "schreiben"}]}

    @app.get(f"{A}/apps")
    async def apps():
        return [{"app": k["name"], "aktiv": True} for k in s.kinder(s.ordner("Apps")["id"])]

    @app.get(f"{A}/speicher")
    async def platz():
        return {"verfuegbar": True, "gesamt": 10**12, "frei": 5 * 10**11}

    @app.put(f"{A}/aktionen")
    @app.post(f"{A}/aktionen")
    async def aktionen():
        return {}

    @app.get(f"{A}/anfragen")
    async def anfragen(warten: float = 0):
        await asyncio.sleep(min(warten, 20))
        return []

    @app.get(f"{A}/pfad")
    async def nach_pfad(pfad: str):
        k = s.finden(pfad)
        if k is None:
            raise HTTPException(404, "Nicht gefunden")
        return s.aus(k)

    @app.post(f"{A}/ordner")
    async def ordner(e: dict):
        return s.aus(s.ordner(e["pfad"]))

    @app.put(f"{A}/datei")
    async def datei(pfad: str, request: Request):
        daten = await request.body()
        k = s.finden(pfad)
        pruefen(k, request)
        ort, _, name = pfad.rpartition("/")
        k = k or s.neu(name, s.ordner(ort)["id"], "datei", inhaltstyp=request.headers.get("content-type"))
        return s.aus(s.inhalt(k, daten))

    @app.get(f"{A}/aenderungen")
    async def aenderungen(ordner: UUID, seit: int = 0, anzahl: int = 500):
        wurzel = s.pfad(s.holen(str(ordner)))
        neue = [j for j in s.journal if j["seq"] > seit][:anzahl]
        return {"eintraege": [j for j in neue if j["pfade"].startswith(wurzel)], "bis": neue[-1]["seq"] if neue else seit,
                "luecke": False}

    @app.get(f"{A}/ereignisse")
    async def ereignisse(ordner: UUID, seit: int = 0):
        async def strom():
            stand = seit
            while True:
                neu = await aenderungen(ordner, stand)
                if neu["bis"] > stand:
                    stand = neu["bis"]
                    yield f"event: aenderungen\ndata: {json.dumps(neu)}\n\n"
                else:
                    yield ": lebt\n\n"
                await asyncio.sleep(0.05)
        return StreamingResponse(strom(), media_type="text/event-stream")

    @app.get(A + "/knoten/{kennung}")
    async def lesen(kennung: str):
        return s.aus(s.holen(kennung))

    @app.delete(A + "/knoten/{kennung}", status_code=204)
    async def loeschen(kennung: str):
        k = s.holen(kennung)
        for x in [k, *s.begleiter(kennung)]:         # ein Ordner meldet nur sich, nicht was in ihm liegt
            s.melden(x, "geloescht")
        for x in s.darunter(k):
            s.papierkorb[x["id"]] = s.knoten.pop(x["id"])

    @app.get(A + "/knoten/{kennung}/kinder")
    async def kinder(kennung: str, ab: int = 0, anzahl: int = 200):
        return [s.aus(k) for k in s.kinder(s.holen(kennung)["id"])[ab:ab + anzahl]]

    def bereich(daten: bytes, typ: str | None, request: Request) -> Response:
        kopf = request.headers.get("range", "").removeprefix("bytes=")
        if not kopf:
            return Response(daten, media_type=typ)
        von, _, bis = kopf.partition("-")
        return Response(daten[int(von):int(bis) + 1 if bis else None], status_code=206, media_type=typ)

    @app.get(A + "/knoten/{kennung}/inhalt")
    async def inhalt(kennung: str, request: Request):
        k = s.holen(kennung)
        return bereich(s.versionen[kennung][-1][1], k["inhaltstyp"], request)

    @app.put(A + "/knoten/{kennung}/inhalt")
    async def neue_version(kennung: str, request: Request):
        k = s.holen(kennung)
        pruefen(k, request)
        k["inhaltstyp"] = request.headers.get("content-type") or k["inhaltstyp"]
        return s.aus(s.inhalt(k, await request.body()))

    @app.get(A + "/knoten/{kennung}/versionen")
    async def versionen(kennung: str):
        s.holen(kennung)
        alle = s.versionen[kennung]
        return [{"id": v, "groesse": len(d), "erstellt_am": z, "aktuell": v == alle[-1][0]} for v, d, z in reversed(alle)]

    @app.get(A + "/knoten/{kennung}/versionen/{version}/inhalt")
    async def version(kennung: str, version: str, request: Request):
        daten = next((d for v, d, _ in s.versionen.get(kennung, []) if v == version), None)
        if daten is None:
            raise HTTPException(404, "Nicht gefunden")
        return bereich(daten, None, request)

    @app.patch(A + "/knoten/{kennung}/felder")
    async def felder(kennung: str, e: dict):
        k = s.holen(kennung)
        k["felder"] = {n: w for n, w in {**k["felder"], **e["felder"]}.items() if w is not None}
        s.melden(k, "felder")
        return s.aus(k)

    @app.post(A + "/knoten/{kennung}/ort")
    async def ort(kennung: str, e: dict):
        k = s.holen(kennung)
        name = e.get("name") or k["name"]
        ziel = s.holen(e["ordner_id"])["id"]
        if any(x["name"] == name and x["id"] != kennung for x in s.kinder(ziel)):
            raise HTTPException(409, "Name vergeben")
        alt = _stamm(k["name"])
        k.update(name=name, parent_id=ziel)
        k["geaendert_am"] = _jetzt()
        s.melden(k, "verschoben")
        for b in s.begleiter(kennung):
            b.update(name=_stamm(name) + b["name"].removeprefix(alt), parent_id=ziel)
            s.melden(b, "verschoben")
        return s.aus(k)

    @app.get(A + "/knoten/{kennung}/begleiter")
    async def begleiter(kennung: str):
        s.holen(kennung)
        return [s.aus(b) for b in s.begleiter(kennung)]

    @app.put(A + "/knoten/{kennung}/begleiter/{rolle}")
    async def begleiter_schreiben(kennung: str, rolle: str, zusatz: str, request: Request):
        haupt = s.holen(kennung)
        daten = await request.body()
        b = next((x for x in s.begleiter(kennung) if x["rolle"] == rolle), None)
        pruefen(b, request)
        b = b or s.neu(_stamm(haupt["name"]) + zusatz, haupt["parent_id"], "datei", haupt_id=kennung, rolle=rolle,
                       inhaltstyp=request.headers.get("content-type"))
        return s.aus(s.inhalt(b, daten))

    @app.post(A + "/knoten/{kennung}/loesen")
    async def loesen(kennung: str):
        k = s.holen(kennung)
        k["haupt_id"] = None
        return s.aus(k)

    @app.post("/api/v1/auth/login")
    async def anmelden():
        return {"token": "schein", "benutzer": NUTZER}

    @app.get("/api/v1/auth/status")
    async def status():
        return {"angemeldet": True, "benutzer": NUTZER}

    return app


@contextmanager
def laufend(app: FastAPI, port: int) -> Iterator[str]:
    """Als echter Server in einem eigenen Faden (der Ereignisstrom braucht eine echte Verbindung)."""
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", timeout_graceful_shutdown=1))
    faden = threading.Thread(target=server.run, daemon=True)
    faden.start()
    while not server.started:
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        faden.join(5)


if __name__ == "__main__":
    import uvicorn

    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8697)
    uvicorn.run(app_bauen(), host="127.0.0.1", port=p.parse_args().port, log_level="warning")
