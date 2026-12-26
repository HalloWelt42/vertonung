"""Aufträge in Worten für die Seite Aufträge: was gegeben war und was herauskam, statt der Rohwerte (HELF-657)."""

from __future__ import annotations

from typing import Any

from appkern.auftraege import Angabe

from .transkription.einstellungen import SPRECHER_WEGE
from .uebersetzen import SPRACHEN

Werte = dict[str, Any]


def _sprache(wert: Any) -> str:
    return "erkennen" if wert in (None, "", "auto") else SPRACHEN.get(str(wert), str(wert))


def _dauer(sekunden: Any) -> str:
    if not isinstance(sekunden, (int, float)):
        return ""
    s = round(sekunden)
    stunden, rest = divmod(s, 3600)
    return (f"{stunden}:" if stunden else "") + f"{rest // 60:02d}:{rest % 60:02d}"


def _zeilen(abschnitt: str, *paare: tuple[str, Any]) -> list[Angabe]:
    """Nur, was etwas sagt: leere Angaben bleiben weg."""
    return [Angabe(abschnitt=abschnitt, titel=titel, text=str(text)) for titel, text in paare if text not in (None, "")]


def _gesprochen(erg: Werte | None) -> list[Angabe]:
    if not erg:
        return []
    return _zeilen("ergebnis", ("Dauer", _dauer(erg.get("dauer_s"))), ("Abschnitte", erg.get("abschnitte")),
                   ("Ersatzstimme", erg.get("ersatz") or None), ("Liegt in", erg.get("pfad")))


def dienst(e: Werte, erg: Werte | None) -> list[Angabe]:
    """Eine andere App ließ eine Aufnahme vertonen, etwa ein Video"""
    stimme = e.get("stimme") or {}
    # die Kennung einer eigenen Stimme sagt nichts; ihr Name steht im Plan
    name = "aus der Aufnahme" if e.get("stimmen") == "original" else stimme.get("name") or ("eigene Stimme" if stimme.get("knoten_id") else "Vorgabe")
    von, nach = _sprache(e.get("ausgangssprache")), _sprache(e.get("sprache"))
    return _zeilen("eingabe", ("Von", e.get("von")), ("Aufnahme", e.get("name")),
                   ("Sprache", nach if von == nach else f"{von} nach {nach}"), ("Stimme", name)) + _gesprochen(erg)


def vertonen(e: Werte, erg: Werte | None) -> list[Angabe]:
    return _zeilen("eingabe", ("Von", e.get("von"))) + _gesprochen(erg)


def transkribieren(e: Werte, erg: Werte | None) -> list[Angabe]:
    aus = _zeilen("eingabe", ("Von", e.get("von")), ("Aufnahme", e.get("name")), ("Sprache", _sprache(e.get("sprache"))),
                  ("Hördienst", e.get("hoerdienst")), ("Sprecher", SPRECHER_WEGE.get(str(e.get("sprecher")), e.get("sprecher"))),
                  ("Ab", _dauer(e.get("anhaengen_ab"))))
    if erg:
        aus += _zeilen("ergebnis", ("Dauer", _dauer(erg.get("dauer_s"))), ("Beiträge", erg.get("segmente")),
                       ("Sprecher", erg.get("sprecher") or None), ("Liegt in", erg.get("pfad")))
    return aus


def umwandeln(e: Werte, erg: Werte | None) -> list[Angabe]:
    ziel = e.get("ziel") or {}
    kbit = f", {ziel['kbit']} kbit/s" if ziel.get("kbit") else ""
    kanaele = "Stereo" if ziel.get("kanaele") == 2 else "Mono"
    aus = _zeilen("eingabe", ("Von", e.get("von")), ("Format", f"{str(ziel.get('format', '')).upper()}{kbit}, {kanaele}"))
    return aus + (_zeilen("ergebnis", ("Größe", f"{erg['groesse'] / 1024**2:.2f} MB".replace(".", ","))) if erg and erg.get("groesse") else [])
