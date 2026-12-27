"""Werk mit nachgestelltem Sprechdienst (echter Ton aus ffmpeg, Länge nach Text) und der Tonarbeit, die hier rechnet
(`TonHier`, im Betrieb der Tondienst auf dem Mac): Vorlesen als MP3, nur Geändertes neu sprechen, Aussetzer wiederholen,
Ersatzstimme, zeitgenau in Format und Länge der Quelle, Zwischenspeicher im Browser spielbar."""

import asyncio
from pathlib import Path

import numpy as np
import pytest

from appkern.ton import Ton, TonHier, Tonformat, programm, wav

from app.modell.plan import StimmWahl
from app.planen import Segment, aus_dialog, aus_segmenten, aus_text
from app.sprechen import Katalogstimme
from app.werk.werk import Werk, ziel_format

SERENA = StimmWahl(art="katalog", name="serena")
STUMM = StimmWahl(art="katalog", name="stumm")


class Schein:
    """Spricht 15 Zeichen je Sekunde als Sinuston; die Stimme "stumm" liefert Stille, `aussetzer` Texte einmal leer."""

    def __init__(self, aussetzer: set[str] | None = None) -> None:
        self.aufrufe: list[tuple[str, str]] = []
        self.aussetzer = set(aussetzer or ())

    async def sprechen(self, text, stimme, sprache, tempo, ziel: Path, *, titel=""):
        name = stimme.name if isinstance(stimme, Katalogstimme) else "klon"
        self.aufrufe.append((name, text))
        dauer = max(0.3, len(text) / 15) / tempo
        laut = "0" if name == "stumm" or text in self.aussetzer else "0.5"
        self.aussetzer.discard(text)
        p = await asyncio.create_subprocess_exec(programm("ffmpeg"), "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi",
                                                 "-i", f"sine=f=330:d={dauer:.3f}:sample_rate=24000", "-af", f"volume={laut}",
                                                 "-ac", "1", "-c:a", "pcm_s16le", str(ziel))
        assert await p.wait() == 0
        return ziel


async def _stimme(w):
    return Katalogstimme(w.name)


async def _nichts(*_):
    return None


async def ausfuehren(werk, plan, tmp_path, name="ergebnis", quelle=None):
    format, endung = ziel_format(plan.art, plan.ziel.format, "128k", quelle)
    ziel = tmp_path / f"{name}{endung}"
    neu, gelegt = await werk.ausfuehren(plan, stimme=_stimme, speicher=tmp_path / "speicher", ziel=ziel, format=format,
                                        fortschritt=_nichts, pruefen=_nichts, komfort=1.15, hoechstens=1.5, spaeter=0.8)
    assert gelegt.wellenform and gelegt.datei.dauer_s > 0
    return neu, ziel


async def test_vorlesen_mp3_und_nur_geaendertes(tmp_path):
    schein = Schein(aussetzer={"Zweiter Satz mit etwas mehr Text darin."})
    werk = Werk(TonHier(), schein, ersatzstimme=lambda: "aiden")
    plan = aus_text("Brief", "Erster Satz hier. Zweiter Satz mit etwas mehr Text darin. Dritter.", SERENA)
    neu, ziel = await ausfuehren(werk, plan, tmp_path)
    e = await Ton().eigenschaften(ziel)
    assert (e.rate, e.kanaele, e.kodierung) == (24000, 1, "mp3")
    erwartet = sum(a.dauer_s for a in neu.abschnitte) + 0.35 * 2
    assert e.dauer_s == pytest.approx(erwartet, abs=0.12)
    assert [a.bericht.versuche for a in neu.abschnitte] == [1, 2, 1]          # der Aussetzer wurde wiederholt
    assert all(neu.stand(a) == "gesprochen" for a in neu.abschnitte)

    speicher = sorted((tmp_path / "speicher").glob("*.wav"))
    assert len(speicher) == 3 and all(wav.dauer(d) > 0 for d in speicher)          # 16 Bit, ohne Wandlung abspielbar

    schein.aufrufe.clear()
    neu.abschnitte[2].text = "Dritter, jetzt anders."
    neu2, _ = await ausfuehren(werk, neu, tmp_path, "zweiter")
    assert schein.aufrufe == [("serena", "Dritter, jetzt anders.")]            # nur der geänderte


async def test_ersatzstimme_nie_stumm(tmp_path):
    schein = Schein()
    werk = Werk(TonHier(), schein, ersatzstimme=lambda: "aiden")
    plan = aus_dialog("Szene", "Mara: Hallo, wer ist da?\nJonas: Niemand, schlaf weiter.", {"Jonas": STUMM}, SERENA)
    neu, ziel = await ausfuehren(werk, plan, tmp_path)
    assert [a.bericht.ersatz for a in neu.abschnitte] == [False, True]
    assert ("aiden", "Niemand, schlaf weiter.") in schein.aufrufe
    werte = await Ton().lesen(ziel, 24000)
    assert float(np.max(np.abs(werte))) > 0.03                                 # Prüfton 1/8 mal 0,5, nicht still


async def test_neue_synthesefassung_erhaelt_alte_ergebnisse(tmp_path, monkeypatch):
    from app.modell import plan as modell

    schein = Schein()
    werk = Werk(TonHier(), schein, ersatzstimme=lambda: "aiden")
    plan = aus_text("Brief", "Der vollständige erste Satz.", SERENA)
    plan.abschnitte[0].original = "The complete first sentence."
    plan.abschnitte[0].uebersetzt_aus = modell.uebersetzungssumme(plan.abschnitte[0].original, plan.sprache)
    monkeypatch.setattr(modell, "SYNTHESEFASSUNG", "vorher")
    alt, _ = await ausfuehren(werk, plan, tmp_path, "vorher")
    dateien = {p: p.read_bytes() for p in (tmp_path / "speicher").glob("*.wav")}
    schein.aufrufe.clear()
    monkeypatch.setattr(modell, "SYNTHESEFASSUNG", "nachher")
    assert len(alt.zu_sprechen()) == 1 and not alt.zu_uebersetzen()
    neu, _ = await ausfuehren(werk, alt, tmp_path, "nachher")
    assert len(schein.aufrufe) == 1 and neu.stand(neu.abschnitte[0]) == "gesprochen"
    assert len(list((tmp_path / "speicher").glob("*.wav"))) == 2
    assert all(p.read_bytes() == inhalt for p, inhalt in dateien.items())
    schein.aufrufe.clear()
    await ausfuehren(werk, neu, tmp_path, "wiederholt")
    assert schein.aufrufe == []


async def test_gewolltes_schnelles_tempo_ist_kein_aussetzer(tmp_path):
    schein = Schein()
    werk = Werk(TonHier(), schein, ersatzstimme=lambda: "aiden")
    plan = aus_text("Brief", "Dieser ganze Satz wird absichtlich mit dem doppelten Tempo vorgelesen.", SERENA)
    plan.rollen[0].tempo = 2.0
    neu, _ = await ausfuehren(werk, plan, tmp_path)
    assert len(schein.aufrufe) == 1
    assert not neu.abschnitte[0].bericht.ersatz and neu.abschnitte[0].bericht.versuche == 1
    assert neu.abschnitte[0].dauer_s < len(plan.abschnitte[0].text) / 25


async def test_zeitgenau_wie_quelle(tmp_path):
    schein = Schein()
    werk = Werk(TonHier(), schein, ersatzstimme=lambda: "aiden")
    seg = [Segment(1.0, 3.0, "Kurzer erster Satz.", "Anna"),
           Segment(3.2, 4.0, "Ein deutlich zu langer zweiter Satz, der nicht passt.", "Krüger"),
           Segment(8.0, 9.0, "Danach wieder Ruhe.", "Anna")]
    plan = aus_segmenten("Runde", seg, {}, SERENA, quelle=None, quelle_dauer_s=12.0)
    neu, ziel = await ausfuehren(werk, plan, tmp_path, quelle=Tonformat(rate=48000, kanaele=2, kodierung="pcm_s16le"))
    e = await Ton().eigenschaften(ziel)
    assert (e.rate, e.kanaele, e.kodierung) == (48000, 2, "pcm_s16le") and e.dauer_s == pytest.approx(12.0, abs=0.02)
    wege = [a.bericht.weg for a in neu.abschnitte]
    assert wege[0] == "frei" and wege[1] in ("gestaucht", "luecke") and neu.abschnitte[1].bericht.stauchung >= 1.0


async def test_kurz_weg_bricht_nichts_ab(tmp_path, monkeypatch):
    """Sprechdienst und Tondienst kurz weg (Neustart der Leitstelle oder des Maschinenraums): der Auftrag wartet, meldet
    es und spricht weiter, statt zu scheitern."""
    import asyncio as aio

    from appkern.leitstelle import DienstWeg

    from app.geduld import Geduld, GeduldigesSprechen

    async def sofort(_):
        return None
    monkeypatch.setattr(aio, "sleep", sofort)

    class Holprig(Schein):
        weg = 1

        async def sprechen(self, *a, **kw):
            if self.weg:
                self.weg -= 1
                raise DienstWeg("Stimmklon noch nicht gemeldet", nochmal_in=1)
            return await super().sprechen(*a, **kw)

    class HolprigerTon(TonHier):
        weg = 1

        async def legen(self, *a, **kw):
            if self.weg:
                self.weg -= 1
                raise DienstWeg("Tondienst startet", nochmal_in=1)
            return await super().legen(*a, **kw)

    meldungen = []

    async def melden(text):
        meldungen.append(text)
    geduld = Geduld(melden=melden)
    werk = Werk(geduld.ton(HolprigerTon()), GeduldigesSprechen(Holprig(), geduld), ersatzstimme=lambda: "aiden")
    neu, ziel = await ausfuehren(werk, aus_text("Kurz", "Ein Satz.", SERENA), tmp_path)
    assert ziel.is_file() and neu.abschnitte[0].bericht.versuche == 1
    assert [m.split(":")[0] for m in meldungen] == ["Sprechen", "Tondienst"]


ZEHN = " ".join(f"Das ist der Satz mit der Nummer {w}." for w in
                ("eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn"))


async def test_nach_einem_abbruch_geht_es_beim_naechsten_abschnitt_weiter(tmp_path):
    """TV-21: Der Lauf scheitert mitten im Sprechen. Der neue bekommt den Plan ohne jedes Ergebnis (nur das Ende schreibt
    ihn zurück) und spricht trotzdem nur den Rest; ein unvollständig abgelegter Abschnitt zählt nicht als fertig."""
    class Bricht(Schein):
        async def sprechen(self, text, *a, **kw):
            if "sieben" in text:
                raise RuntimeError("Leitstelle weg")
            return await super().sprechen(text, *a, **kw)

    plan = aus_text("Brief", ZEHN, SERENA)
    erster = Bricht()
    with pytest.raises(RuntimeError, match="Leitstelle weg"):
        await ausfuehren(Werk(TonHier(), erster, ersatzstimme=lambda: "aiden"), plan, tmp_path)
    assert len(erster.aufrufe) == 6 and all(a.gesprochen_als is None for a in plan.abschnitte)
    dritter = next((tmp_path / "speicher").glob("00003-*.json"))
    dritter.unlink()                                                           # der Ton liegt da, der Beleg fehlt

    zweiter = Schein()
    neu, ziel = await ausfuehren(Werk(TonHier(), zweiter, ersatzstimme=lambda: "aiden"), plan, tmp_path)
    gesprochen = [t.rsplit(" ", 1)[1].strip(".") for _, t in zweiter.aufrufe]
    assert gesprochen == ["drei", "sieben", "acht", "neun", "zehn"]
    assert all(neu.stand(a) == "gesprochen" and a.bericht for a in neu.abschnitte) and ziel.is_file()
    assert not list((tmp_path / "speicher").glob("neu-*"))


async def test_sprechplaetze_teilen_sich_eine_schlange(tmp_path):
    """Zwei Rechner, einer deutlich schneller: jeder nimmt sich den nächsten Abschnitt, sobald er frei ist. Nichts doppelt,
    nichts vergessen, die Reihenfolge macht der Plan."""
    class Rechner(Schein):
        def __init__(self, pause: float) -> None:
            super().__init__()
            self.pause = pause

        async def sprechen(self, *a, **kw):
            await asyncio.sleep(self.pause)
            return await super().sprechen(*a, **kw)

    schnell, langsam = Rechner(0.0), Rechner(0.6)
    schritte = []

    async def fortschritt(anteil, text):
        schritte.append((anteil, text))
    plan = aus_text("Brief", ZEHN, SERENA)
    werk = Werk(TonHier(), schnell, ersatzstimme=lambda: "aiden", plaetze=[schnell, langsam])
    neu, gelegt = await werk.ausfuehren(plan, stimme=_stimme, speicher=tmp_path / "speicher", ziel=tmp_path / "e.wav",
                                        format=ziel_format("vorlesen", "wav", "128k", None)[0], fortschritt=fortschritt,
                                        pruefen=_nichts, komfort=1.15, hoechstens=1.5, spaeter=0.8)
    alle = [t for _, t in schnell.aufrufe + langsam.aufrufe]
    assert sorted(alle) == sorted(a.text for a in plan.abschnitte)
    assert len(schnell.aufrufe) > len(langsam.aufrufe) >= 1
    assert [a.nr for a in neu.abschnitte] == list(range(1, 11)) and all(neu.stand(a) == "gesprochen" for a in neu.abschnitte)
    anteile = [a for a, _ in schritte]
    assert anteile == sorted(anteile) and schritte[0][1] == "Abschnitt 1 von 10"


async def test_ein_fehler_beendet_alle_sprechplaetze(tmp_path):
    class Kaputt(Schein):
        async def sprechen(self, *a, **kw):
            raise RuntimeError("kaputt")

    class Endlos(Schein):
        beendet = False

        async def sprechen(self, *a, **kw):
            try:
                await asyncio.sleep(60)
            finally:
                self.beendet = True

    endlos = Endlos()
    werk = Werk(TonHier(), endlos, ersatzstimme=lambda: "aiden", plaetze=[endlos, Kaputt()])
    with pytest.raises(RuntimeError, match="kaputt"):
        await asyncio.wait_for(ausfuehren(werk, aus_text("Brief", ZEHN, SERENA), tmp_path), 20)
    assert endlos.beendet
