"""Schnittstelle der Vertonung unter /api/v1. Alles hinter der Anmeldung (Kellerwolke-Konto oder App-Schlüssel einer
anderen App); Inhalte für `<audio>` unter /api/v1/inhalt auch mit dem Inhalts-Cookie."""

from fastapi import FastAPI

from appkern.app import fehler_behandeln

from ..ablage.plaene import Unlesbar
from ..ablage.stimmen import KeineKellerwolke, ProbeZuKurz
from ..sprechen import KeineLeitstelle
from ..teile import KeinRechtAufStimme, Teile
from ..transkription import api as transkription_api
from ..vertonungen.quelle import GibtEsNicht, NichtMoeglich
from ..vertonungen.tubevault import TubeVaultFehler
from . import dienst, inhalt, plaene, sprechen, stimmen, vertonungen


def einbinden(app: FastAPI, teile: Teile) -> None:
    fehler_behandeln(app, {KeineKellerwolke: 503, KeineLeitstelle: 503, Unlesbar: 422, ProbeZuKurz: 422,
                           KeinRechtAufStimme: 403, GibtEsNicht: 404, NichtMoeglich: 409, TubeVaultFehler: 502, **transkription_api.FEHLER})
    for modul in (stimmen, plaene, sprechen, inhalt, dienst, vertonungen):
        app.include_router(modul.router(teile))
    transkription_api.einbinden(app, teile.transkription)
