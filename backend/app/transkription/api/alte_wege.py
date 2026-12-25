"""Seitenwege der früheren App Transkription: Verweise auf Transkripte und Aufnahmen, die in anderen Apps stehen (etwa an
Karten der Pinnwand), führen weiter zum Ziel. Die Kennungen sind dieselben geblieben (HELF-657)."""

from fastapi import APIRouter
from fastapi.responses import RedirectResponse

LISTE = "/notizen"
ZIELE = {"transkripte": "transkript", "aufnahmen": "aufnahme", "sprecher": "sprecher", "woerterbuch": "woerterbuch"}
OHNE_KENNUNG_LISTE = {"transkripte", "aufnahmen"}


def neuer_weg(bereich: str, rest: str = "") -> str:
    if not rest and bereich in OHNE_KENNUNG_LISTE:
        return LISTE
    return "/".join(t for t in (LISTE, ZIELE[bereich], rest) if t)


def router() -> APIRouter:
    r = APIRouter(include_in_schema=False)
    for bereich in ZIELE:
        def weiter(rest: str = "", bereich: str = bereich) -> RedirectResponse:
            return RedirectResponse(neuer_weg(bereich, rest), status_code=307)

        r.add_api_route(f"/{bereich}/{{rest:path}}", weiter, methods=["GET"])
        r.add_api_route(f"/{bereich}", lambda ziel=neuer_weg(bereich): RedirectResponse(ziel, status_code=307), methods=["GET"])
    return r
