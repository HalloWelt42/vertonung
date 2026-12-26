"""Verzeichnis der Notizen: jede Aufnahme unter Aufnahmen mit ihrem Text, ihrem Ordner und wo sie verwendet wird. Wie der
Suchindex nur ein Abbild der Kellerwolke (siehe `abgleich`), damit Liste, Ordner und Suche auch bei vielen Aufnahmen
sofort da sind. Der Text selbst steht im Transkript; hier wird er nur dazugelesen."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Literal
from uuid import UUID

from appkern.datenbank import Datenbank
from appkern.kellerwolke import Kellerwolke, Knoten
from pydantic import BaseModel, Field

from .ablage import orte
from .suchindex import Fundstelle, Suchindex, fundstellen_bedingung, wie_name

STUFEN = ["""
CREATE TABLE aufnahme (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    ordner TEXT NOT NULL,
    pfad TEXT NOT NULL,
    art TEXT NOT NULL,
    groesse INTEGER,
    dauer_s REAL,
    verwendet TEXT NOT NULL,
    geaendert_am TEXT NOT NULL
);
CREATE INDEX aufnahme_geaendert ON aufnahme (geaendert_am DESC);
CREATE INDEX aufnahme_ordner ON aufnahme (ordner);
CREATE TABLE notizordner (id TEXT PRIMARY KEY, ordner TEXT NOT NULL);
""", """
-- bis zum nächsten Abgleich (bei jedem Start) gilt die bisherige Zeit
ALTER TABLE aufnahme ADD COLUMN aufgenommen_am TEXT NOT NULL DEFAULT '';
UPDATE aufnahme SET aufgenommen_am = geaendert_am;
"""]


class Verwendung(BaseModel):
    """Eine Seite einer anderen App, in der die Notiz steht (etwa in Klartext)."""

    app: str
    kennung: str = Field(max_length=200)
    titel: str = Field(max_length=200)
    adresse: str | None = Field(None, max_length=1000)


class Notiz(BaseModel):
    id: UUID
    name: str
    ordner: str = Field(description="relativ zu Aufnahmen; leer: ohne Ordner")
    art: Literal["ton", "video", "text"] = Field(description="text: die Aufnahme ist weg, ihr Text blieb")
    groesse: int | None
    dauer_s: float | None
    geaendert_am: datetime = Field(description="letzter Eingriff an der Datei")
    aufgenommen_am: datetime = Field(description="früheste belegte Zeit, bleibt bei späteren Eingriffen gleich")
    transkript_id: UUID | None = None
    anfang: str = Field("", description="womit der Text beginnt")
    verwendet: list[Verwendung] = Field(default_factory=list)
    fundstellen: list[Fundstelle] = Field(default_factory=list)


class NotizOrdner(BaseModel):
    ordner: str
    anzahl: int


class NotizenSeite(BaseModel):
    gesamt: int
    alle: int
    ohne_text: int
    ordner: list[NotizOrdner]
    eintraege: list[Notiz]


def verwendungen(knoten: Knoten) -> list[Verwendung]:
    return [Verwendung.model_validate(v) for v in (knoten.felder.get(orte.FELD_VERWENDET) or [])]


def _notiz(z: dict) -> Notiz:
    return Notiz(id=z["id"], name=z["text_name"] or orte.anzeigename(z["name"]), ordner=z["ordner"], art=z["art"],
                 groesse=z["groesse"], dauer_s=z["dauer_s"] or z["text_dauer"], geaendert_am=z["geaendert_am"],
                 aufgenommen_am=datetime.fromisoformat(z["zeit"]).astimezone(),     # ohne Zone: Ortszeit (Altbestand)
                 transkript_id=z["transkript_id"], anfang=z["anfang"] or "", verwendet=json.loads(z["verwendet"]))


# Der Text kann älter sein als die Datei (Altbestand, später hochgeladen)
FELDER = ("a.*, CASE WHEN t.erstellt_am < a.aufgenommen_am THEN t.erstellt_am ELSE a.aufgenommen_am END AS zeit, t.id AS transkript_id, t.name AS text_name, t.dauer_s AS text_dauer, t.anfang AS anfang "
          "FROM aufnahme a LEFT JOIN transkript t ON t.quelle_id = a.id OR t.id = a.id")
MitText = Literal["ohne", "mit"]


class Notizen:
    def __init__(self, db: Datenbank, index: Suchindex) -> None:
        self.db = db
        self.index = index

    async def einrichten(self) -> None:
        await self.db.einrichten("notizen", STUFEN)

    # --- Abbild der Kellerwolke -------------------------------------------------------------------------------------

    @staticmethod
    def _relativ(pfad: str, zweig: str) -> str | None:
        """Ort unter Aufnahmen; None: liegt nicht dort."""
        wurzel = orte.ort(zweig, orte.AUFNAHMEN)
        return pfad.removeprefix(wurzel + "/") if pfad.startswith(wurzel + "/") else None

    async def eintragen(self, k: Knoten, zweig: str) -> None:
        """Eine Aufnahme oder ein Ordner, neu oder geändert; was nicht (mehr) dazugehört, fällt heraus."""
        ort = self._relativ(k.pfad, zweig)
        art = "text" if orte.ist_transkript(k) else orte.art_der_aufnahme(k)
        if ort is None or (not k.ist_ordner and (art is None or k.haupt_id is not None)):
            await self.entfernen(k.id)
        elif k.ist_ordner:
            await self.db.ausfuehren("INSERT OR REPLACE INTO notizordner (id, ordner) VALUES (?,?)", (str(k.id), ort))
        else:
            await self.db.ausfuehren(
                "INSERT OR REPLACE INTO aufnahme (id, name, ordner, pfad, art, groesse, dauer_s, verwendet, geaendert_am, "
                "aufgenommen_am) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (str(k.id), k.name, ort.rpartition("/")[0], k.pfad, art, k.groesse, k.felder.get(orte.FELD_DAUER),
                 json.dumps([v.model_dump() for v in verwendungen(k)], ensure_ascii=False), k.geaendert_am.isoformat(),
                 orte.aufgenommen_am(k).isoformat()))

    async def entfernen(self, knoten_id: UUID | str) -> list[str]:
        """Eine Aufnahme oder ein Ordner ist weg, ein Ordner mit allem darin (die Kellerwolke nennt dann nur ihn).
        Liefert die Transkripte, die damit auch weg sind."""
        kennung = str(knoten_id)
        ordner = await self.db.zeile("SELECT ordner FROM notizordner WHERE id = ?", (kennung,))
        if ordner is None:
            await self.db.ausfuehren("DELETE FROM aufnahme WHERE id = ?", (kennung,))
            return []
        ort = ordner["ordner"]
        darin, werte = "(ordner = ? OR substr(ordner, 1, ?) = ?)", (ort, len(ort) + 1, f"{ort}/")
        weg = await self.db.zeilen(f"SELECT t.id FROM transkript t WHERE t.quelle_id IN (SELECT id FROM aufnahme WHERE {darin})", werte)
        for tabelle in ("aufnahme", "notizordner"):
            await self.db.ausfuehren(f"DELETE FROM {tabelle} WHERE {darin}", werte)
        return [z["id"] for z in weg]

    async def bekannte(self) -> set[str]:
        return {z["id"] for z in await self.db.zeilen("SELECT id FROM aufnahme UNION SELECT id FROM notizordner")}

    # --- Lesen ------------------------------------------------------------------------------------------------------

    async def seite(self, *, ordner: str | None = None, suche: str = "", text: MitText | None = None, sprache: str | None = None,
                    sprecher: list[str] | None = None, ab: int = 0, anzahl: int = 50) -> NotizenSeite:
        """Neueste zuerst. `ordner` None: alle; leer: die ohne Ordner. Gesucht wird im Namen und im Text."""
        begriffe = suche.split()
        wo, werte = ["1 = 1"], []
        if ordner is not None:
            wo.append("a.ordner = ?")
            werte.append(ordner)
        if text:
            wo.append("t.id IS NULL" if text == "ohne" else "t.id IS NOT NULL")
        if sprache:
            wo.append("t.sprache = ?")
            werte.append(sprache)
        for name in sprecher or []:
            wo.append("EXISTS (SELECT 1 FROM transkript_sprecher s WHERE s.transkript_id = t.id AND s.name = ?)")
            werte.append(name)
        if begriffe:
            im_text, text_werte = fundstellen_bedingung(begriffe)
            im_namen, name_werte = wie_name("a.name", begriffe)
            wo.append(f"(t.id IN (SELECT transkript_id FROM fundstelle WHERE {im_text}) OR ({im_namen}))")
            werte += [*text_werte, *name_werte]
        basis = f"{FELDER} WHERE {' AND '.join(wo)} GROUP BY a.id"
        gesamt = (await self.db.zeile(f"SELECT count(*) AS n FROM (SELECT {basis})", werte))["n"]
        zeilen = await self.db.zeilen(f"SELECT {basis} ORDER BY zeit DESC, a.id LIMIT ? OFFSET ?", [*werte, anzahl, ab])
        eintraege = [_notiz(z) for z in zeilen]
        if begriffe:
            for e in eintraege:
                if e.transkript_id:
                    e.fundstellen = await self.index.fundstellen(e.transkript_id, begriffe)
        zahlen = {z["ordner"]: z["n"] for z in await self.db.zeilen("SELECT ordner, count(*) AS n FROM aufnahme GROUP BY ordner")}
        leere = {z["ordner"]: 0 for z in await self.db.zeilen("SELECT ordner FROM notizordner")}
        namen = sorted({**leere, **zahlen}.items(), key=lambda x: x[0].casefold())
        ohne = await self.db.zeile("SELECT count(*) AS n FROM aufnahme a WHERE a.art != 'text' AND NOT EXISTS "
                                   "(SELECT 1 FROM transkript t WHERE t.quelle_id = a.id)")
        return NotizenSeite(gesamt=gesamt, alle=sum(zahlen.values()), ohne_text=ohne["n"], eintraege=eintraege,
                            ordner=[NotizOrdner(ordner=o, anzahl=n) for o, n in namen if o])

    async def eine(self, knoten_id: UUID | str) -> Notiz | None:
        z = await self.db.zeile(f"SELECT {FELDER} WHERE a.id = ?", (str(knoten_id),))
        return _notiz(z) if z else None


async def umziehen(kw: Kellerwolke, wurzel: Knoten, k: Knoten, name: str | None, ordner: str | None) -> Knoten:
    """Umbenennen und in einen Ordner legen (leer: keiner; ein neuer entsteht); das Transkript zieht mit. Ein belegter
    Name bekommt eine Zahl."""
    ziel = wurzel if ordner == "" else await kw.ordner(orte.ort(wurzel.pfad, ordner)) if ordner is not None else None
    ort = ziel.pfad if ziel else k.pfad.rpartition("/")[0]
    if orte.ist_transkript(k):
        stamm, endung = k.name.removesuffix(orte.ENDUNG), orte.ENDUNG
    else:
        stamm, punkt, endung = k.name.rpartition(".")
        stamm, endung = (stamm, f".{endung}") if punkt else (k.name, "")
    if name:
        stamm = orte.dateiname(name).removesuffix(orte.ENDUNG)
    n = 1
    while (da := await kw.finden(f"{ort}/{(neu := f'{stamm}{f' ({n})' if n > 1 else ''}{endung}')}")) is not None and da.id != k.id:
        n += 1
    return k if da is not None else await kw.umziehen(k.id, ziel.id if ziel else k.parent_id, neu)
