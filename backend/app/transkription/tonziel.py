"""In welchem Format eine Aufnahme liegen soll (HELF-713). Der Browser schreibt Opus, AAC oder unveränderten Ton (WAV);
wählt der Nutzer etwas anderes, wandelt ein Auftrag die abgelegte Datei um: gleiche Datei, neue Fassung, neue Endung."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, Field

from appkern.ton import Eigenschaften, Tonformat

Format = Literal["opus", "mp3", "m4a", "flac", "wav"]

# Endung, Kodierer und Inhaltstyp je Format; dahinter, was schon als dieses Format gilt
_ART: dict[str, tuple[str, str, str, tuple[str, ...]]] = {
    "opus": (".ogg", "libopus", "audio/ogg", (".webm", ".ogg", ".oga", ".opus")),
    "mp3": (".mp3", "libmp3lame", "audio/mpeg", (".mp3",)),
    "m4a": (".m4a", "aac", "audio/mp4", (".m4a", ".mp4", ".aac")),
    "flac": (".flac", "flac", "audio/flac", (".flac",)),
    "wav": (".wav", "pcm_s16le", "audio/wav", (".wav",)),
}
OPUS_RATE = 48000                       # Opus kennt nur wenige Raten, 48 kHz ist seine eigene
HOECHSTE_RATE = 48000                   # mehr nimmt MP3 nicht


class Tonziel(BaseModel):
    format: Format
    kbit: int | None = Field(None, ge=16, le=512, description="Kilobit je Sekunde, nur für Opus, MP3 und M4A")
    kanaele: int = Field(1, ge=1, le=2)

    @property
    def endung(self) -> str:
        return _ART[self.format][0]

    @property
    def inhaltstyp(self) -> str:
        return _ART[self.format][2]

    def erfuellt(self, name: str) -> bool:
        """Liegt die Datei schon in diesem Format vor? Dann bleibt sie, wie sie ist."""
        return PurePosixPath(name).suffix.lower() in _ART[self.format][3]

    def tonformat(self, eig: Eigenschaften | None) -> Tonformat:
        """Nie mehr Kanäle und keine höhere Rate, als aufgenommen wurde."""
        rate = OPUS_RATE if self.format == "opus" else min((eig.rate if eig else None) or HOECHSTE_RATE, HOECHSTE_RATE)
        kanaele = min(self.kanaele, (eig.kanaele if eig else None) or self.kanaele)
        bitrate = f"{self.kbit}k" if self.kbit and self.format in ("opus", "mp3", "m4a") else None
        return Tonformat(rate=rate, kanaele=kanaele, kodierung=_ART[self.format][1], bitrate=bitrate)

    def name(self, bisher: str) -> str:
        return f"{PurePosixPath(bisher).stem}{self.endung}"
