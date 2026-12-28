"""Der Vertonungsplan (Datei `<Stamm>.vertonung.json`, Format `vertonung/1`): Rollen mit Stimmen und Abschnitte mit
Text, auf Wunsch mit Zeitfenster. Ein einziges Werk führt jeden Plan aus; die Arten unterscheiden sich nur darin, wie
der Plan entsteht. Ob ein Abschnitt neu gesprochen werden muss, entscheidet seine Prüfsumme (Text, Stimme, Tempo,
Sprache) gegen die, mit der er zuletzt gesprochen wurde."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, computed_field, model_validator

Art = Literal["vorlesen", "dialog", "zeitgenau"]
ARTEN: dict[str, str] = {"vorlesen": "Vorlesen", "dialog": "Dialog", "zeitgenau": "Zeitgenau"}
Zielformat = Literal["mp3", "wav", "flac", "ogg", "wie_quelle", "m4a"]   # m4a: zeitgenau, AAC wie die Quelle
Stand = Literal["offen", "gesprochen", "veraltet", "geaendert"]   # veraltet: unverändert, aber mit älterer Sprachausgabe
Klonmodus = Literal["auto", "icl", "abdruck"]   # wie eine Klonstimme spricht (siehe sprechen.mit_modus)
SPAETER_HINWEIS_S = 1.0      # erst ab hier fällt es auf, dass ein Abschnitt später beginnt (auch in der Oberfläche: plan.svelte.ts)
Weg = Literal["frei", "luecke", "gestaucht", "geschoben"]
# Neue Sprachweitergabe, vollständige Ausgabe und echtes Tempo: frühere Ergebnisse bleiben, werden aber neu erzeugt.
SYNTHESEFASSUNG = "2"
# Wer SYNTHESEFASSUNG hebt, trägt die bisherige hier ein: so bleibt erkennbar, was nur älter und nicht geändert ist (HELF-644)
FRUEHERE_SYNTHESEFASSUNGEN: tuple[str, ...] = ()


def pruefsumme(*teile: str) -> str:
    return hashlib.sha256("\x1f".join(teile).encode("utf-8")).hexdigest()[:20]


class StimmWahl(BaseModel):
    art: Literal["klon", "katalog"]
    knoten_id: UUID | None = None          # Referenz der Klonstimme
    name: str | None = None                # feste Stimme des Sprechdienstes; ohne Namen seine Vorgabe

    @model_validator(mode="after")
    def _vollstaendig(self) -> StimmWahl:
        if self.art == "klon" and self.knoten_id is None:
            raise ValueError("Klonstimme ohne Referenz")
        return self

    @classmethod
    def fest(cls, name: str) -> StimmWahl:
        """Eine feste Stimme des Sprechdienstes; leer heißt seine Vorgabe."""
        return cls(art="katalog", name=name.strip() or None)

    @property
    def schluessel(self) -> str:
        return f"klon:{self.knoten_id}" if self.art == "klon" else f"katalog:{self.name or ''}"


class Rolle(BaseModel):
    kennung: str = Field(pattern=r"^r[0-9]{1,3}$")
    name: str = Field(min_length=1, max_length=80)
    stimme: StimmWahl
    tempo: float = Field(1.0, ge=0.5, le=2.0)
    klonmodus: Klonmodus = "auto"


AUSSPRACHE_HINWEIS = 0.15       # ab dieser Wortfehlerquote beim Zurückhören ist ein Abschnitt ein Hinweis wert


class Bericht(BaseModel):
    """Wie ein Abschnitt entstand: Versuche, Ersatzstimme, Teilstücke; zeitgenau auch Lage, Stauchung und Versatz; nach
    der Ausspracheprüfung die Wortfehlerquote beim Zurückhören und die abweichenden Stellen."""

    versuche: int = 1
    ersatz: bool = False
    stuecke: int = 1
    weg: Weg | None = None
    stauchung: float = 1.0
    versatz_s: float = 0.0
    aussprache: float | None = None                         # 0 bis 1; None: nicht geprüft
    woerter: int | None = None                              # Wörter des Gesprochenen beim Abgleich: Gewicht der Quote
    abweichungen: list[str] = Field(default_factory=list)   # "soll -> gehört", höchstens acht

    @property
    def mit_hinweis(self) -> bool:
        """Für den Filter "Mit Hinweis": gestaucht, geschoben, mit Ersatzstimme gesprochen oder auffällig gehört."""
        return (self.stauchung > 1.0001 or self.versatz_s > SPAETER_HINWEIS_S or self.ersatz
                or (self.aussprache or 0.0) > AUSSPRACHE_HINWEIS)


class Abschnitt(BaseModel):
    nr: int = Field(ge=1)
    rolle: str
    text: str = Field(min_length=1, max_length=5000)        # was gesprochen wird (bei Übersetzung: die Übersetzung)
    original: str | None = Field(None, max_length=5000)     # Text in der Sprache der Quelle, wenn übersetzt wird
    uebersetzt_aus: str | None = None                       # Prüfsumme von Original und Zielsprache der Übersetzung
    start: float | None = Field(None, ge=0)
    ende: float | None = Field(None, ge=0)
    pause_danach_s: float = Field(0.35, ge=0, le=10)
    gesprochen_als: str | None = None      # Prüfsumme beim letzten Sprechen
    dauer_s: float | None = None           # Länge des Gesprochenen (vor dem Stauchen)
    bericht: Bericht | None = None

    def gesprochen(self, sprache: str) -> str:
        """Was tatsächlich gesprochen wird: die Sprechfassung des Textes (Zahlen, Zeiten, Werte ausgeschrieben)."""
        from ..sprechfassung import sprechbar        # spät: die Regeln brauchen das Modell nicht
        return sprechbar(self.text, sprache)

    def soll(self, rolle: Rolle, sprache: str) -> str:
        return pruefsumme(SYNTHESEFASSUNG, *self._angaben(rolle, sprache))

    def _angaben(self, rolle: Rolle, sprache: str) -> list[str]:
        """Was der Nutzer bestimmt: Text (als Sprechfassung), Stimme, Tempo, Sprache, Klonmodus."""
        angaben = [self.gesprochen(sprache).strip(), rolle.stimme.schluessel, f"{rolle.tempo:.3f}", sprache]
        if rolle.klonmodus != "auto":                 # "auto" ändert die Summe nicht (ältere Pläne bleiben gesprochen)
            angaben.append(rolle.klonmodus)
        return angaben

    def frueher(self, rolle: Rolle, sprache: str) -> set[str]:
        """Prüfsummen derselben Angaben nach früheren Rechnungen: mit älteren Synthesefassungen, bis 19.11.2026 ganz ohne
        und anfangs (18.10.2026) aus dem Text selbst statt aus seiner Sprechfassung, damals noch ohne Klonmodus."""
        angaben = self._angaben(rolle, sprache)
        summen = {pruefsumme(f, *angaben) for f in FRUEHERE_SYNTHESEFASSUNGEN} | {pruefsumme(*angaben)}
        if rolle.klonmodus == "auto":
            summen.add(pruefsumme(self.text.strip(), *angaben[1:]))
        return summen

    def uebersetzung_noetig(self, sprache: str) -> bool:
        return self.original is not None and self.uebersetzt_aus != uebersetzungssumme(self.original, sprache)

    def stand(self, rolle: Rolle, sprache: str) -> Stand:
        if self.gesprochen_als is None:
            return "offen"
        if self.gesprochen_als == self.soll(rolle, sprache):
            return "gesprochen"
        return "veraltet" if self.gesprochen_als in self.frueher(rolle, sprache) else "geaendert"


def uebersetzungssumme(original: str, sprache: str) -> str:
    return pruefsumme(original.strip(), sprache)


class Quelle(BaseModel):
    knoten_id: UUID
    pfad: str
    etag: str | None = None


class Ziel(BaseModel):
    format: Zielformat = "mp3"
    hintergrund: bool | None = None        # zeitgenau: Musik und Geräusche behalten; None: wie eingestellt


class Aussprachebild(BaseModel):
    """Ausspracheprüfung über den ganzen Plan."""

    quote: float          # nach Wörtern gewichtet: ein verhörter Einwurf aus einem Wort zählt ein Wort, nicht einen Abschnitt
    auffaellig: int       # Abschnitte über AUSSPRACHE_HINWEIS
    geprueft: int


class Ergebnis(BaseModel):
    knoten_id: UUID
    pfad: str
    dauer_s: float
    erstellt_am: datetime
    wellenform: list[int] = Field(default_factory=list)   # 0 bis 100 je Punkt, für den Spieler


class Plan(BaseModel):
    format: Literal["vertonung/1"] = "vertonung/1"
    art: Art
    name: str = Field(min_length=1, max_length=200)
    quelle: Quelle | None = None
    quelle_dauer_s: float | None = None    # zeitgenau: Länge der Aufnahme, das Ergebnis wird mindestens so lang
    sprache: str = "de"                    # in dieser Sprache wird gesprochen
    ausgangssprache: str | None = None     # Sprache der Quelle, wenn übersetzt wird
    rollen: list[Rolle] = Field(min_length=1)
    abschnitte: list[Abschnitt] = Field(default_factory=list)
    ziel: Ziel = Field(default_factory=Ziel)
    ergebnis: Ergebnis | None = None
    geaendert_am: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def _stimmig(self) -> Plan:
        kennungen = [r.kennung for r in self.rollen]
        if len(set(kennungen)) != len(kennungen):
            raise ValueError("Rollen doppelt")
        for a in self.abschnitte:
            if a.rolle not in kennungen:
                raise ValueError(f"Abschnitt {a.nr}: unbekannte Rolle {a.rolle}")
        if self.art == "zeitgenau" and any(a.start is None or a.ende is None for a in self.abschnitte):
            raise ValueError("Zeitgenau braucht Zeiten in jedem Abschnitt")
        return self

    @computed_field
    @property
    def aussprache(self) -> Aussprachebild | None:
        """Gesamtquote der Ausspracheprüfung, nach Wörtern gewichtet (K3c, 18.10.2026: kurze Einwürfe trieben das
        einfache Mittel auf 18 %). Ältere Berichte ohne Wortzahl zählen je Abschnitt einmal."""
        geprueft = [a.bericht for a in self.abschnitte if a.bericht is not None and a.bericht.aussprache is not None]
        if not geprueft:
            return None
        gewicht = sum(b.woerter or 1 for b in geprueft)
        return Aussprachebild(quote=round(sum((b.aussprache or 0.0) * (b.woerter or 1) for b in geprueft) / gewicht, 3),
                              auffaellig=sum(1 for b in geprueft if (b.aussprache or 0.0) > AUSSPRACHE_HINWEIS), geprueft=len(geprueft))

    def rolle(self, kennung: str) -> Rolle:
        return next(r for r in self.rollen if r.kennung == kennung)

    def stand(self, a: Abschnitt) -> Stand:
        return a.stand(self.rolle(a.rolle), self.sprache)

    def zu_sprechen(self) -> list[Abschnitt]:
        return [a for a in self.abschnitte if self.stand(a) != "gesprochen" or a.uebersetzung_noetig(self.sprache)]

    def veraltet(self) -> list[Abschnitt]:
        """Unverändert, aber mit älterer Sprachausgabe gesprochen; ein neuer Lauf spricht sie mit (Teil von zu_sprechen)."""
        return [a for a in self.abschnitte if self.stand(a) == "veraltet" and not a.uebersetzung_noetig(self.sprache)]

    def zu_uebersetzen(self) -> list[Abschnitt]:
        return [a for a in self.abschnitte if a.uebersetzung_noetig(self.sprache)]
