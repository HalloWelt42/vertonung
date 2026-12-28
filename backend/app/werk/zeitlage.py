"""Zeitlage für zeitgenaues Sprechen (Regeln des Nutzers): ein Abschnitt beginnt an seiner Zeit in der Quelle; reicht
sein Fenster nicht, nutzt er erst die Stille bis zum nächsten Abschnitt, dann beginnt der nächste etwas später
(höchstens `spaeter`, und nur so weit, dass er selbst ohne Stauchen auskommt). Erst danach wird gestaucht (bis `komfort`
unauffällig, höchstens `hoechstens`), was dann noch fehlt, wird geschoben. Nie gekürzt, nie abgeschnitten; die
Abschnitte überlappen nie (der nächste beginnt frühestens, wenn der vorige endet). Nach dem Sprechen sagt `spannen`, wo
jeder Abschnitt im Ergebnis liegt (für die Ausspracheprüfung und die Übersetzung als Untertitel)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..modell.plan import Plan, Weg

KOMFORT = 1.15
HOECHSTENS = 1.5
SPAETER_S = 0.8              # um so viel darf ein Abschnitt später beginnen, damit der vorige nicht gestaucht wird
ABSTAND_S = 0.05             # kleiner Atemzug vor dem nächsten Abschnitt


@dataclass(frozen=True)
class Fenster:
    start: float
    ende: float
    dauer_s: float           # Länge des Gesprochenen, ungestaucht


@dataclass(frozen=True)
class Lage:
    beginn: float
    stauchung: float
    weg: Weg
    versatz_s: float
    platz_s: float | None = None      # bis zur Grenze des Abschnitts; None: hinten offen

    def laenge(self, dauer_s: float) -> float:
        return dauer_s / self.stauchung


def _grenzen(fenster: list[Fenster], quelle_ende: float, spaeter: float) -> list[float]:
    """Bis wann jeder Abschnitt spätestens fertig sein muss, von hinten gerechnet: bis zum Beginn des nächsten, plus dem,
    was dieser an Luft hat."""
    grenzen: list[float] = []
    ende = quelle_ende
    for f in reversed(fenster):
        grenzen.append(ende)
        luft = min(max(ende - f.start - f.dauer_s, 0.0), spaeter)
        ende = f.start + luft - ABSTAND_S
    return grenzen[::-1]


def legen(fenster: list[Fenster], *, quelle_ende: float | None = None, komfort: float = KOMFORT,
          hoechstens: float = HOECHSTENS, spaeter: float = SPAETER_S) -> list[Lage]:
    grenzen = _grenzen(fenster, quelle_ende if quelle_ende else math.inf, spaeter)
    lagen: list[Lage] = []
    frei_ab = 0.0
    for i, f in enumerate(fenster):
        beginn = max(f.start, frei_ab)
        verfuegbar = grenzen[i] - beginn
        stauchung = 1.0
        if f.dauer_s <= f.ende - beginn:
            weg: Weg = "frei"
        elif f.dauer_s <= verfuegbar:
            weg = "luecke"
        else:
            stauchung = min(f.dauer_s / max(verfuegbar, 1e-3), hoechstens)
            weg = "gestaucht"
        versatz = round(beginn - f.start, 3)
        if versatz > 0.01:                    # später als in der Quelle: der vorige reichte hinein
            weg = "geschoben"
        lagen.append(Lage(beginn=round(beginn, 3), stauchung=round(stauchung, 4), weg=weg, versatz_s=max(versatz, 0.0),
                          platz_s=round(max(verfuegbar, 0.0), 3) if math.isfinite(verfuegbar) else None))
        frei_ab = beginn + f.dauer_s / stauchung
    return lagen


@dataclass(frozen=True)
class Spanne:
    nr: int
    von: float
    bis: float


def spannen(plan: Plan) -> list[Spanne]:
    """Wo jeder gesprochene Abschnitt im Ergebnis liegt: zeitgenau an seiner Lage (Beginn plus Versatz, Länge
    gestaucht), sonst nacheinander mit den Pausen dazwischen."""
    aus, t = [], 0.0
    for a in plan.abschnitte:
        if not a.dauer_s:
            continue
        b = a.bericht
        if plan.art == "zeitgenau":
            von = (a.start or 0.0) + (b.versatz_s if b else 0.0)
            laenge = a.dauer_s / (b.stauchung if b else 1.0)
        else:
            von, laenge = t, a.dauer_s
            t += a.dauer_s + a.pause_danach_s
        aus.append(Spanne(a.nr, round(von, 3), round(von + laenge, 3)))
    return aus
