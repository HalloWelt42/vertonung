"""Verzeichnis der Vertonungen (SQLite, nur ein Index): je Plan Name, Art, Hauptdatei, Rollen und Stimmen, Stand
(offen, Hinweise) und Ergebnis. Die Wahrheit sind die Dateien in der Kellerwolke; nach jedem Schreiben eines Plans
wird sein Eintrag neu geschrieben. `rechnung` ist die Synthesefassung, nach der die Zahlen eines Eintrags entstanden: hebt
eine neue Fassung der App sie, werden ältere Einträge nachgerechnet (HELF-644)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel

from appkern.datenbank import Datenbank

from .modell.plan import SYNTHESEFASSUNG, Art, Plan

STUFEN = ["""
CREATE TABLE IF NOT EXISTS plan (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, art TEXT NOT NULL, haupt_id TEXT NOT NULL, haupt_pfad TEXT NOT NULL,
  anfrage_id TEXT, rollen TEXT NOT NULL, abschnitte INTEGER NOT NULL, offen INTEGER NOT NULL, hinweise INTEGER NOT NULL,
  ergebnis_id TEXT, ergebnis_pfad TEXT, dauer_s REAL, geaendert_am TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS plan_geaendert ON plan (geaendert_am DESC);
""", """
ALTER TABLE plan ADD COLUMN veraltet INTEGER NOT NULL DEFAULT 0;
ALTER TABLE plan ADD COLUMN rechnung TEXT NOT NULL DEFAULT '';
""", """
ALTER TABLE plan ADD COLUMN ergebnis_am TEXT;
ALTER TABLE plan ADD COLUMN ergebnis_groesse INTEGER;
ALTER TABLE plan ADD COLUMN erledigt_am TEXT;
"""]


class RolleKurz(BaseModel):
    name: str
    stimme: str


class Eintrag(BaseModel):
    id: UUID
    name: str
    art: Art
    haupt_id: UUID
    haupt_pfad: str
    anfrage_id: UUID | None = None
    rollen: list[RolleKurz]
    abschnitte: int
    offen: int                 # neu zu sprechen, einschließlich `veraltet`
    veraltet: int = 0          # davon unverändert, nur mit älterer Sprachausgabe
    hinweise: int
    ergebnis_id: UUID | None = None
    ergebnis_pfad: str | None = None
    dauer_s: float | None = None
    geaendert_am: datetime
    ergebnis_am: datetime | None = None
    ergebnis_groesse: int | None = None        # Bytes; None: noch nicht nachgesehen
    erledigt_am: datetime | None = None        # vom Nutzer abgehakt; ein neues Ergebnis ist wieder neu


class Seite(BaseModel):
    gesamt: int
    eintraege: list[Eintrag]


def zahlen(plan: Plan) -> tuple[int, int, int]:
    """offen, veraltet, hinweise"""
    return (len(plan.zu_sprechen()), len(plan.veraltet()),
            sum(1 for a in plan.abschnitte if a.bericht and a.bericht.mit_hinweis))


class Verzeichnis:
    def __init__(self, db: Datenbank) -> None:
        self.db = db

    async def einrichten(self) -> None:
        await self.db.einrichten("verzeichnis", STUFEN)

    async def eintragen(self, plan: Plan, plan_id: UUID, haupt_id: UUID, haupt_pfad: str, stimmen_namen: dict[str, str],
                        anfrage_id: UUID | None = None, *, groesse: int | None = None) -> None:
        rollen = [RolleKurz(name=r.name, stimme=stimmen_namen.get(r.stimme.schluessel, r.stimme.name or "Klonstimme"))
                  for r in plan.rollen]
        offen, veraltet, hinweise = zahlen(plan)
        e = plan.ergebnis
        await self.db.ausfuehren(
            "INSERT INTO plan (id, name, art, haupt_id, haupt_pfad, anfrage_id, rollen, abschnitte, offen, hinweise, "
            "ergebnis_id, ergebnis_pfad, dauer_s, geaendert_am, veraltet, rechnung, ergebnis_am, ergebnis_groesse) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, art=excluded.art, haupt_id=excluded.haupt_id, "
            "haupt_pfad=excluded.haupt_pfad, anfrage_id=excluded.anfrage_id, rollen=excluded.rollen, "
            "abschnitte=excluded.abschnitte, offen=excluded.offen, hinweise=excluded.hinweise, "
            "ergebnis_id=excluded.ergebnis_id, ergebnis_pfad=excluded.ergebnis_pfad, dauer_s=excluded.dauer_s, "
            "geaendert_am=excluded.geaendert_am, veraltet=excluded.veraltet, rechnung=excluded.rechnung, "
            "erledigt_am=CASE WHEN excluded.ergebnis_am IS plan.ergebnis_am THEN plan.erledigt_am END, "
            "ergebnis_groesse=COALESCE(excluded.ergebnis_groesse, "
            "CASE WHEN excluded.ergebnis_am IS plan.ergebnis_am THEN plan.ergebnis_groesse END), "
            "ergebnis_am=excluded.ergebnis_am",
            (str(plan_id), plan.name, plan.art, str(haupt_id), haupt_pfad, str(anfrage_id) if anfrage_id else None,
             json.dumps([r.model_dump() for r in rollen], ensure_ascii=False), len(plan.abschnitte), offen,
             hinweise, str(e.knoten_id) if e else None, e.pfad if e else None, e.dauer_s if e else None,
             plan.geaendert_am.isoformat(), veraltet, SYNTHESEFASSUNG,
             e.erstellt_am.isoformat() if e else None, groesse))

    async def nachrechnen(self, plan: Plan, plan_id: UUID) -> None:
        """Nur die Zahlen eines Eintrags aus einer älteren Rechnung; ein inzwischen neu geschriebener Eintrag bleibt."""
        await self.db.ausfuehren(
            "UPDATE plan SET offen=?, veraltet=?, hinweise=?, rechnung=? WHERE id=? AND rechnung<>? AND geaendert_am=?",
            (*zahlen(plan), SYNTHESEFASSUNG, str(plan_id), SYNTHESEFASSUNG, plan.geaendert_am.isoformat()))

    async def nachzurechnen(self) -> list[Eintrag]:
        return [self._eintrag(z) for z in await self.db.zeilen("SELECT * FROM plan WHERE rechnung<>?", (SYNTHESEFASSUNG,))]

    def _eintrag(self, z) -> Eintrag:
        return Eintrag(**{**dict(z), "rollen": json.loads(z["rollen"])})

    async def seite(self, *, art: str | None = None, suche: str = "", ab: int = 0, anzahl: int = 50) -> Seite:
        bed, werte = [], []
        if art:
            bed.append("art = ?")
            werte.append(art)
        if suche.strip():
            bed.append("(name LIKE ? OR haupt_pfad LIKE ?)")
            werte += [f"%{suche.strip()}%"] * 2
        wo = f" WHERE {' AND '.join(bed)}" if bed else ""
        gesamt = (await self.db.zeile(f"SELECT COUNT(*) AS n FROM plan{wo}", tuple(werte)))["n"]
        zeilen = await self.db.zeilen(f"SELECT * FROM plan{wo} ORDER BY geaendert_am DESC LIMIT ? OFFSET ?",
                                      (*werte, anzahl, ab))
        return Seite(gesamt=gesamt, eintraege=[self._eintrag(z) for z in zeilen])

    async def alle(self) -> list[Eintrag]:
        return [self._eintrag(z) for z in await self.db.zeilen("SELECT * FROM plan ORDER BY geaendert_am DESC")]

    async def erledigen(self, ids: list[str], erledigt: bool) -> None:
        for i in ids:
            await self.db.ausfuehren("UPDATE plan SET erledigt_am=? WHERE id=?",
                                     (datetime.now(UTC).isoformat() if erledigt else None, i))

    async def groesse_nachtragen(self, plan_id: UUID, groesse: int) -> None:
        await self.db.ausfuehren("UPDATE plan SET ergebnis_groesse=? WHERE id=?", (groesse, str(plan_id)))

    async def zaehlen(self) -> dict[str, int]:
        zeilen = await self.db.zeilen("SELECT art, COUNT(*) AS n FROM plan GROUP BY art")
        return {z["art"]: z["n"] for z in zeilen}

    async def eintrag(self, plan_id: UUID | str) -> Eintrag | None:
        z = await self.db.zeile("SELECT * FROM plan WHERE id = ?", (str(plan_id),))
        return self._eintrag(z) if z else None

    async def entfernen(self, plan_id: UUID | str) -> None:
        await self.db.ausfuehren("DELETE FROM plan WHERE id = ?", (str(plan_id),))
