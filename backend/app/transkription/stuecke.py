"""Laufende Aufnahmen in Stücken (HELF-719): das Gerät schickt den Ton schon während der Aufnahme, Stück für Stück mit
laufender Nummer. Beim Beenden wird daraus eine Datei in der Kellerwolke. Reißt die Aufnahme ab und das Gerät meldet sich
nicht mehr, macht der Server aus allem, was lückenlos angekommen ist, selbst eine Notiz; kommt der Rest später doch noch,
ersetzt die ganze Aufnahme den Anfang.

Ein Ordner je Aufnahme: `stand.json` (was das Gerät dazu sagt, und was daraus wurde) und `stuecke/000000.bin` ... Ein Stück
gilt erst, wenn es ganz da ist (vorläufige Datei, dann umbenannt); dasselbe Stück darf mehrfach kommen. Die Stücke des
Browsers ergeben hintereinander eine gültige Datei, auch wenn hinten etwas fehlt; unveränderter Ton (PCM) bekommt hier
seinen Kopf. Gerechnet wird nichts: das macht wie immer der Tondienst."""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import struct
import time
from collections import defaultdict
from collections.abc import AsyncIterable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from appkern.app import Begleiter
from appkern.kellerwolke import Knoten, NichtGefunden

from .ablage import orte
from .tonziel import Tonziel

if TYPE_CHECKING:
    from .teile import Teile

log = logging.getLogger("vertonung.stuecke")
TAKT_S = 30.0
AUFHEBEN_S = 30 * 86400.0          # so lange darf der Rest einer abgerissenen Aufnahme noch nachkommen
FREI_MIN = 2 * 1024**3             # darunter nimmt der Server nichts mehr an; das Gerät behält seine Stücke
WAV_MAX = 0xFFFFFFFF
KENNUNG = r"^[A-Za-z0-9-]{8,64}$"
ENDUNG = r"\.[a-z0-9]{1,8}$"


class Unbekannt(LookupError):
    """Der Server kennt diese Aufnahme nicht (mehr); das Gerät fängt mit dem Senden von vorn an."""


class Beschaeftigt(RuntimeError):
    """An der Notiz arbeitet gerade ein Auftrag; später noch einmal."""


class KeinPlatz(RuntimeError):
    pass


class Unvollstaendig(RuntimeError):
    def __init__(self, fehlend: list[int]) -> None:
        super().__init__(f"Es fehlen {len(fehlend)} Stücke")
        self.fehlend = fehlend


class PcmArt(BaseModel):
    rate: int = Field(ge=8000, le=384000)
    kanaele: int = Field(ge=1, le=2)


class Marke(BaseModel):
    zeit: float = Field(ge=0)
    titel: str = Field(min_length=1, max_length=200)


class Kopf(BaseModel):
    """Was das Gerät über seine Aufnahme sagt; kommt beim Start, bei jeder Änderung und als Lebenszeichen."""

    name: str = Field(min_length=1, max_length=200, pattern=ENDUNG, description="mit der Endung, die der Browser schreibt")
    typ: str = Field(max_length=120, pattern=r"^(audio|video)/")
    ordner: str = Field("", max_length=300)
    fortsetzen: UUID | None = Field(None, description="der Ton kommt hinten an diese Aufnahme")
    ziel: Tonziel | None = None
    pcm: PcmArt | None = Field(None, description="die Stücke sind 16-Bit-PCM ohne Kopf")
    marker: list[Marke] = Field(default_factory=list, max_length=5000)


class Ergebnis(BaseModel):
    aufnahme_id: UUID
    anzahl: int                    # so viele Stücke stecken darin
    endgueltig: bool               # vom Gerät beendet; sonst nach einem Abriss vom Server


class Stand(BaseModel):
    kopf: Kopf
    von: str = ""
    ergebnis: Ergebnis | None = None


def wav_kopf(laenge: int, art: PcmArt) -> bytes:
    block = art.kanaele * 2
    return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", min(WAV_MAX, 36 + laenge), b"WAVE", b"fmt ", 16, 1, art.kanaele, art.rate,
                       art.rate * block, block, 16, b"data", min(WAV_MAX, laenge))


async def freier_weg(teile: Teile, ordner: str, name: str) -> str:
    """Der Pfad für `name`; ein belegter Name bekommt eine Zahl angehängt."""
    p, n = PurePosixPath(name), 1
    while await teile.zugang().finden(weg := orte.ort(ordner, f"{p.stem}{f' ({n})' if n > 1 else ''}{p.suffix}")) is not None:
        n += 1
    return weg


async def umwandeln_lassen(teile: Teile, k: Knoten, ziel: Tonziel | None, von: str) -> None:
    from .arten import UmwandelnEingabe
    if ziel and (orte.art_der_aufnahme(k) or "ton") == "ton" and not ziel.erfuellt(k.name):
        await teile.geruest.auftraege.einreihen("umwandeln", UmwandelnEingabe(aufnahme_id=k.id, ziel=ziel, von=von),
                                                titel=f"{orte.anzeigename(k.name)}: {ziel.format.upper()}")


async def ablegen(teile: Teile, inhalt: bytes | Path | AsyncIterable[bytes], *, name: str, ordner: str = "", typ: str | None = None,
                  ziel: Tonziel | None = None, von: str = "", felder: dict[str, Any] | None = None) -> Knoten:
    """Eine neue Aufnahme in die Kellerwolke: die Liste kennt sie sofort, und kommt der Ton in einem anderen Format als
    gewünscht, wandelt ihn danach ein Auftrag um."""
    kw = teile.zugang()
    ort = await teile.transkripte.ordner()
    if unter := orte.unterordner(ordner):
        ort = await kw.ordner(orte.ort(ort.pfad, unter))
    weg = await freier_weg(teile, ort.pfad, orte.dateiname(name).removesuffix(orte.ENDUNG))
    k = await kw.schreiben(weg, inhalt, nur_neu=True, inhaltstyp=typ)
    if felder:
        k = await kw.felder_setzen(k.id, felder)
    await teile.notizen.eintragen(k, (await kw.ich()).zweig)
    teile.nebenbei(teile.dauer_merken(k))
    await teile.geruest.protokoll.eintragen("aufnahme.hochgeladen", k.name, bezug_art="aufnahme", bezug_name=k.name)
    await umwandeln_lassen(teile, k, ziel, von)
    return k


class Stuecke(Begleiter):
    def __init__(self, teile: Teile) -> None:
        self.teile = teile
        self._sperren: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._seit = time.time()
        self._aufgabe: asyncio.Task | None = None

    # --- Ablage ----------------------------------------------------------------------------------------------------

    @property
    def wurzel(self) -> Path:
        return self.teile.geruest.daten / "aufnahmen-laufend"

    def _ordner(self, kennung: str) -> Path:
        return self.wurzel / kennung

    def lesen(self, kennung: str) -> Stand:
        try:
            return Stand.model_validate_json((self._ordner(kennung) / "stand.json").read_bytes())
        except FileNotFoundError:
            raise Unbekannt(kennung) from None

    def _schreiben(self, kennung: str, stand: Stand) -> None:
        self._sicher(self._ordner(kennung) / "stand.json", stand.model_dump_json().encode())

    @staticmethod
    def _sicher(ziel: Path, daten: bytes) -> None:
        """Ganz oder gar nicht, auch wenn der Strom ausfällt."""
        ziel.parent.mkdir(parents=True, exist_ok=True)
        vorlaeufig = ziel.with_name(f".{ziel.name}.{uuid4().hex}")
        with open(vorlaeufig, "wb") as f:
            f.write(daten)
            f.flush()
            os.fsync(f.fileno())
        vorlaeufig.replace(ziel)

    def nummern(self, kennung: str) -> set[int]:
        ordner = self._ordner(kennung) / "stuecke"
        return {int(d.stem) for d in ordner.glob("[0-9]*.bin")} if ordner.is_dir() else set()

    @staticmethod
    def lueckenlos(nummern: set[int]) -> int:
        n = 0
        while n in nummern:
            n += 1
        return n

    # --- vom Gerät -------------------------------------------------------------------------------------------------

    async def melden(self, kennung: str, kopf: Kopf, von: str) -> tuple[int, Ergebnis | None]:
        """Beginn, Änderung oder Lebenszeichen; antwortet, wie viele Stücke lückenlos da sind."""
        async with self._sperren[kennung]:
            try:
                bisher = self.lesen(kennung).ergebnis
            except Unbekannt:
                bisher = None
            await asyncio.to_thread(self._schreiben, kennung, Stand(kopf=kopf, von=von, ergebnis=bisher))
            return self.lueckenlos(await asyncio.to_thread(self.nummern, kennung)), bisher

    async def annehmen(self, kennung: str, nr: int, daten: bytes) -> None:
        kopf = self._ordner(kennung) / "stand.json"
        if not kopf.is_file():
            raise Unbekannt(kennung)
        if shutil.disk_usage(self.wurzel).free < FREI_MIN:
            raise KeinPlatz("Auf dem Server ist kein Platz mehr")
        await asyncio.to_thread(self._sicher, kopf.parent / "stuecke" / f"{nr:06d}.bin", daten)
        os.utime(kopf)

    async def verwerfen(self, kennung: str) -> None:
        """Der Nutzer will die Aufnahme nicht. Hat der Server nach einem Abriss schon eine Notiz daraus gemacht, kommt sie in
        den Papierkorb, solange niemand sie seither bearbeitet hat."""
        async with self._sperren[kennung]:
            try:
                e = self.lesen(kennung).ergebnis
            except Unbekannt:
                return
            if e and not e.endgueltig and (k := await self._unberuehrt(kennung, e)):
                await self.teile.zugang().loeschen(k.id)
                await self.teile.notizen.entfernen(k.id)
                self.teile.abspielen.vergessen(k.id)
            await asyncio.to_thread(shutil.rmtree, self._ordner(kennung), True)

    async def abschliessen(self, kennung: str, anzahl: int | None = None) -> Ergebnis | None:
        """Zusammensetzen und ablegen. Mit `anzahl` beendet das Gerät die Aufnahme, dann muss jedes Stück da sein
        (`Unvollstaendig` nennt die fehlenden); ohne nimmt der Server nach einem Abriss, was lückenlos da ist. Ein zweiter
        Aufruf liefert dasselbe Ergebnis."""
        async with self._sperren[kennung]:
            stand = self.lesen(kennung)
            bisher = stand.ergebnis
            if bisher and (bisher.endgueltig or anzahl is None):
                return bisher
            da = await asyncio.to_thread(self.nummern, kennung)
            if anzahl is not None and (fehlend := [n for n in range(anzahl) if n not in da]):
                raise Unvollstaendig(fehlend)
            n = self.lueckenlos(da) if anzahl is None else anzahl
            if n == 0:
                await asyncio.to_thread(shutil.rmtree, self._ordner(kennung), True)
                return None
            endgueltig = anzahl is not None
            gleich = bisher is not None and bisher.anzahl == n
            aufnahme_id = bisher.aufnahme_id if bisher and gleich else await self._ablegen(kennung, stand, n, endgueltig)
            stand.ergebnis = Ergebnis(aufnahme_id=aufnahme_id, anzahl=n, endgueltig=endgueltig)
            await asyncio.to_thread(self._schreiben, kennung, stand)
            if endgueltig:
                await asyncio.to_thread(shutil.rmtree, self._ordner(kennung) / "stuecke", True)
            return stand.ergebnis

    # --- zusammensetzen --------------------------------------------------------------------------------------------

    def _zusammensetzen(self, kennung: str, kopf: Kopf, n: int, ziel: Path) -> None:
        stuecke = [self._ordner(kennung) / "stuecke" / f"{i:06d}.bin" for i in range(n)]
        ziel.parent.mkdir(parents=True, exist_ok=True)
        with open(ziel, "wb") as aus:
            if kopf.pcm:
                aus.write(wav_kopf(sum(s.stat().st_size for s in stuecke), kopf.pcm))
            for s in stuecke:
                with open(s, "rb") as q:
                    shutil.copyfileobj(q, aus)

    async def _ablegen(self, kennung: str, stand: Stand, n: int, endgueltig: bool) -> UUID:
        kopf, t, bisher = stand.kopf, self.teile, stand.ergebnis
        endung = PurePosixPath(kopf.name).suffix
        ganz = t.arbeit / "fortsetzen" / f"{uuid4().hex}{endung}"
        await asyncio.to_thread(self._zusammensetzen, kennung, kopf, n, ganz)
        weitergegeben = False
        try:
            if kopf.fortsetzen and bisher is None and (quelle := await self._finden(kopf.fortsetzen)):
                await self._anhaengen(quelle, ganz, kopf, stand.von)
                weitergegeben, aufnahme_id = True, quelle.id
            elif bisher and (alt := await self._unberuehrt(kennung, bisher)):
                aufnahme_id = await self._ersetzen(alt, kopf, ganz, stand.von)
            else:
                name = f"{PurePosixPath(kopf.name).stem} (vollständig){endung}" if bisher else kopf.name
                felder: dict[str, Any] = {} if endgueltig else {orte.FELD_ABGERISSEN: kennung}
                if kopf.marker:
                    felder[orte.FELD_MARKER] = self._marker(kopf)
                aufnahme_id = (await ablegen(t, ganz, name=name, ordner=kopf.ordner, typ=kopf.typ, ziel=kopf.ziel, von=stand.von,
                                             felder=felder)).id
            if not endgueltig:
                await t.geruest.protokoll.eintragen("aufnahme.abgerissen", f"{kopf.name}: Gerät meldet sich nicht mehr, Angekommenes abgelegt",
                                                    bezug_art="aufnahme", bezug_name=stand.von)
            return aufnahme_id
        finally:
            if not weitergegeben:
                ganz.unlink(missing_ok=True)

    @staticmethod
    def _marker(kopf: Kopf) -> list[dict[str, Any]]:
        return [m.model_dump() for m in sorted(kopf.marker, key=lambda m: m.zeit)]

    async def _anhaengen(self, quelle: Knoten, ganz: Path, kopf: Kopf, von: str) -> None:
        from .arten import FortsetzenEingabe
        eingabe = FortsetzenEingabe.model_validate({"aufnahme_id": quelle.id, "stueck": ganz.name, "marker": self._marker(kopf), "von": von or None})
        await self.teile.geruest.auftraege.einreihen("fortsetzen", eingabe, titel=f"{orte.anzeigename(quelle.name)}: weiter aufgenommen")

    async def _finden(self, kennung: UUID) -> Knoten | None:
        try:
            return await self.teile.zugang().knoten(kennung)
        except NichtGefunden:
            return None

    async def _unberuehrt(self, kennung: str, e: Ergebnis) -> Knoten | None:
        """Die Notiz aus dem Abriss, solange nichts dazugekommen ist: kein Text und nicht weiter aufgenommen."""
        from .api.gemeinsam import laufende
        k = await self._finden(e.aufnahme_id)
        if k is None or k.felder.get(orte.FELD_ABGERISSEN) != kennung or await self.teile.transkripte.zur_quelle(k.id) is not None:
            return None
        if str(k.id) in await laufende(self.teile.geruest.auftraege):
            raise Beschaeftigt(f"An {orte.anzeigename(k.name)} arbeitet gerade ein Auftrag")
        return k

    async def _ersetzen(self, alt: Knoten, kopf: Kopf, ganz: Path, von: str) -> UUID:
        """Die ganze Aufnahme als neue Fassung derselben Notiz; der Anfang bleibt in der Kellerwolke zurückholbar."""
        t, kw = self.teile, self.teile.zugang()
        if PurePosixPath(alt.name).suffix.lower() != ganz.suffix and alt.parent_id:      # umgewandelt: wieder das Format des Browsers
            weg = await freier_weg(t, str(PurePosixPath(alt.pfad).parent), f"{PurePosixPath(alt.name).stem}{ganz.suffix}")
            alt = await kw.umziehen(alt.id, alt.parent_id, PurePosixPath(weg).name)
        k = await kw.neue_version(alt.id, ganz, stand=alt.etag or "", inhaltstyp=kopf.typ)
        k = await kw.felder_setzen(k.id, {orte.FELD_ABGERISSEN: None, orte.FELD_DAUER: None, orte.FELD_MARKER: self._marker(kopf) or None})
        t.abspielen.vergessen(k.id)
        await t.notizen.eintragen(k, (await kw.ich()).zweig)
        t.nebenbei(t.dauer_merken(k))
        await umwandeln_lassen(t, k, kopf.ziel, von)
        return k.id

    # --- Abgerissene -----------------------------------------------------------------------------------------------

    async def starten(self) -> None:
        self._seit = time.time()           # war der Server selbst weg, bekommen die Geräte erst wieder ihre Frist
        self._aufgabe = asyncio.create_task(self._wachen(), name="abgerissene-aufnahmen")

    async def stoppen(self) -> None:
        if self._aufgabe is not None:
            self._aufgabe.cancel()
            await asyncio.gather(self._aufgabe, return_exceptions=True)
            self._aufgabe = None

    async def _wachen(self) -> None:
        while True:
            await asyncio.sleep(TAKT_S)
            await self.pruefen()

    async def pruefen(self, jetzt: float | None = None) -> None:
        """Schließt ab, was sich zu lange nicht gemeldet hat; scheitert es (Kellerwolke weg), kommt es im nächsten Takt dran."""
        jetzt = jetzt or time.time()
        frist = self.teile.einstellungen.abriss_min * 60
        for ordner in sorted(self.wurzel.iterdir()) if self.wurzel.is_dir() else []:
            try:
                zuletzt = (ordner / "stand.json").stat().st_mtime
                ergebnis = self.lesen(ordner.name).ergebnis
                if ergebnis is None and jetzt - max(zuletzt, self._seit) >= frist:
                    await self.abschliessen(ordner.name)
                elif ergebnis is not None and jetzt - zuletzt >= AUFHEBEN_S:
                    await asyncio.to_thread(shutil.rmtree, ordner, True)
            except (Unbekannt, FileNotFoundError):
                continue
            except Exception as f:  # noqa: BLE001 - eine Aufnahme darf die anderen nie aufhalten
                log.warning("Abgerissene Aufnahme %s noch nicht abgelegt: %s", ordner.name, f)
