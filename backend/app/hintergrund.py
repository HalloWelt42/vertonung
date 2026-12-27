"""Musik und Geräusche einer Aufnahme behalten (TV-25): ein Dienst zerlegt sie in Stimme und Rest, die neue Stimme kommt über
den Rest. Bleibt unter der Sprache nichts Hörbares, oder fällt der Dienst aus, besteht das Ergebnis aus der Stimme allein.

Der Rest liegt im Zwischenspeicher des Plans: wer einen Satz ändert und neu vertont, wartet nicht noch einmal darauf."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ValidationError

from appkern.kellerwolke import Kellerwolke
from appkern.leitstelle import Halt, Leitstelle, LeitstellenFehler, geduldig
from appkern.ton import Gelegt, Mischen, Tonarbeit, Tonformat

from .einstellungen import AppEinstellungen
from .geduld import Geduld

HOERBAR_DB = -50.0          # darunter ist der Rest nur Rauschen und Reste der Stimme
WELLENFORM = 800


class Hintergrund(BaseModel):
    """Beleg neben dem Rest im Zwischenspeicher."""

    quelle: str                      # Fassung der Aufnahme, zu der er gehört
    dienst: str
    stimme_db: float | None          # Pegel der Originalstimme, solange sie spricht
    rest_db: float | None            # Pegel der lauten Stellen des Rests

    @property
    def hoerbar(self) -> bool:
        return self.rest_db is not None and self.rest_db > HOERBAR_DB


def _beleg(datei: Path) -> Hintergrund | None:
    try:
        return Hintergrund.model_validate_json(datei.read_text("utf-8"))
    except (OSError, ValidationError):
        return None


async def abtrennen(ls: Leitstelle, kw: Kellerwolke, aufnahme_id: UUID, dienst: str, speicher: Path, arbeit: Path,
                    geduld: Geduld, *, titel: str) -> tuple[Hintergrund, Path]:
    """Der Rest der Aufnahme ohne Stimme, als Datei im Zwischenspeicher; schon da, wenn Aufnahme und Dienst gleich sind."""
    ziel, beleg = speicher / "hintergrund.wav", speicher / "hintergrund.json"
    knoten = await kw.knoten(aufnahme_id)
    quelle = knoten.etag or str(knoten.groesse)
    da = _beleg(beleg)
    if da and da.quelle == quelle and da.dienst == dienst and (ziel.is_file() or not da.hoerbar):
        return da, ziel
    datei = arbeit / f"aufnahme{Path(knoten.name).suffix.lower()}"
    await kw.herunterladen(aufnahme_id, datei)

    async def zerlegen() -> Hintergrund:
        zugang = ls.dienst(dienst)
        async with zugang.gebunden():             # abholen bei derselben Instanz, die gerechnet hat
            with open(datei, "rb") as inhalt:     # gestreamt, nie am Stück im Speicher
                a = await zugang.json("POST", "/stimme/entfernen", titel=titel, files={"file": (datei.name, inhalt, "application/octet-stream")})
            h = Hintergrund(quelle=quelle, dienst=dienst, stimme_db=a["stimme_db"], rest_db=a["rest_db"])
            if h.hoerbar:
                neu = ziel.with_suffix(".neu")
                await zugang.herunterladen(f"/tts/audio/{a['rest']['filename']}", neu, titel=titel)
                neu.replace(ziel)
            return h

    try:
        speicher.mkdir(parents=True, exist_ok=True)
        beleg.unlink(missing_ok=True)             # nie ein alter Beleg neben einem neuen Rest
        h = await geduldig(zerlegen, was="Stimme entfernen", warten_bei=(Halt,), melden=geduld.melden, pruefen=geduld.pruefen)
    finally:
        datei.unlink(missing_ok=True)
    beleg.write_text(h.model_dump_json(), "utf-8")
    return h, ziel


async def unterlegen(ton: Tonarbeit, stimme: Path, hintergrund: tuple[Hintergrund, Path] | None, ziel: Path, format: Tonformat,
                     einst: AppEinstellungen, *, titel: str) -> Gelegt | None:
    """Die fertige Tonspur in `format`: Stimme über dem Hintergrund, so laut wie die Stimme im Original. Ohne hörbaren
    Hintergrund nur gewandelt (dann None: Länge und Wellenform der Stimme gelten)."""
    if hintergrund is None or not hintergrund[0].hoerbar:
        await ton.wandeln(stimme, ziel, format, titel=titel)
        return None
    h, datei = hintergrund
    return await ton.mischen(stimme, datei, Mischen(stimme_db=h.stimme_db, absenken_db=einst.hintergrund_leiser_db, format=format,
                                                    endung=ziel.suffix.lower(), wellenform=WELLENFORM), ziel, titel=titel)


AUSFALL = (LeitstellenFehler,)
