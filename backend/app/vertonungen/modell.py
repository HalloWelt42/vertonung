"""Eine Vertonung, wie die Liste sie zeigt."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Zustand = Literal["laeuft", "wartet", "neu", "reste", "erledigt"]
ZUSTAENDE: tuple[Zustand, ...] = ("laeuft", "wartet", "neu", "reste", "erledigt")      # Reihenfolge der Abschnitte
Art = Literal["vorlesen", "dialog", "zeitgenau", "video"]


class Schritt(BaseModel):
    kennung: str
    titel: str
    stand: Literal["fertig", "laeuft", "offen"]
    prozent: int | None = None


class Tonspur(BaseModel):
    id: str
    stimme: str
    standard: bool = False
    hintergrund: bool | None = None          # mit Musik und Geräuschen; None: unbekannt oder trifft nicht zu
    version: str | None = None
    groesse: int | None = None
    dauer_s: float | None = None
    datum: datetime | None = None


class Lauf(BaseModel):
    """Was gerade geschieht oder als Nächstes drankommt."""

    fortschritt: float | None = None
    schritt: str = ""
    schritte: list[Schritt] = Field(default_factory=list)
    stimme: str = ""


class Vertonung(BaseModel):
    id: str                                   # <Quelle>:<Kennung dort>
    quelle: str
    name: str
    zusatz: str = ""                          # Kanal oder Datei
    art: Art
    zustand: Zustand
    datum: datetime | None = None             # worauf sich der Zustand bezieht
    dauer_s: float | None = None
    spuren: list[Tonspur] = Field(default_factory=list)
    groesse: int = 0
    pfad: str = ""                            # wo die Dateien liegen
    grund: str = ""                           # warum sie bei den Resten steht
    lauf: Lauf | None = None
    bild: bool = False
    seite: str = ""                           # Adresse des Videos
    plan_id: UUID | None = None               # eigener Plan mit seinen Sätzen
    anfrage_id: UUID | None = None
    offen: int = 0                            # eigene: so viele Sätze sind geändert und nicht neu gesprochen
    hinweise: int = 0


class Summe(BaseModel):
    anzahl: int = 0
    groesse: int = 0


class QuelleStand(BaseModel):
    """Wie es um eine Herkunft steht."""

    kennung: str
    titel: str
    ok: bool = True
    meldung: str = ""
    angehalten: bool | None = None            # nimmt sie gerade neue Aufträge? None: lässt sich dort nicht anhalten


class Seite(BaseModel):
    eintraege: list[Vertonung]
    gesamt: int
    summen: dict[Zustand, Summe]
    quellen: list[QuelleStand]


class Misslungen(BaseModel):
    id: str
    name: str
    meldung: str


class Geaendert(BaseModel):
    ids: list[str]
    misslungen: list[Misslungen] = Field(default_factory=list)


class NeuVertonen(BaseModel):
    """Womit eine weitere Tonspur entsteht; was fehlt, ist wie eingestellt."""

    stimme: str | None = None
    untertitel: Literal["any", "manual", "never"] | None = None
    hintergrund: bool | None = None


class Auswahl(BaseModel):
    """Was sich beim neuen Vertonen wählen lässt."""

    stimmen: list[str] = Field(default_factory=list)
    stimme: str | None = None
    untertitel: str = "any"
