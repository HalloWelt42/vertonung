"""Schnittstelle des Transkribierens unter /api/v1, dieselben Wege wie früher in der eigenen App (HELF-657): Aufnahmen,
Transkripte, Sprecher, Wörterbuch und Inhalte."""

from fastapi import FastAPI

from ..ablage.transkripte import KeineKellerwolke, Unlesbar
from ..dienste import KeineLeitstelle, KeinSprachmodell
from ..sprachen import UnbekannteSprache
from ..teile import Teile
from . import alte_wege, aufnahmen, inhalt, notizen, sprecher, stuecke, transkripte, woerterbuch
from .konflikt import Konflikt

FEHLER: dict[type[Exception], int] = {KeineKellerwolke: 503, KeineLeitstelle: 503, Unlesbar: 422, KeinSprachmodell: 422,
                                      UnbekannteSprache: 422, Konflikt: 409}


def einbinden(app: FastAPI, teile: Teile) -> None:
    for modul in (notizen, stuecke, aufnahmen, transkripte, sprecher, inhalt, woerterbuch):
        app.include_router(modul.router(teile))
    app.include_router(alte_wege.router())
