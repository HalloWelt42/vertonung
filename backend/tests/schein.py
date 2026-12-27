"""Nachgestellte Leitstelle mit Sprech- und Klondienst (Prüfton, 15 Zeichen je Sekunde, WAV 16 Bit 24 kHz mono) und dem
echten Tondienst, dazu eine Weiche, die nur sie abfängt; alles andere (die echte Kellerwolke) geht durch."""

from __future__ import annotations

import io
import json
import re
import wave

import tempfile
from pathlib import Path

import httpx
import numpy as np

from appkern.testen import Tondienst

HOST = "ls.test"
ADRESSE = f"http://{HOST}"


def ton(dauer_s: float, frequenz: float = 220.0) -> bytes:
    t = np.arange(int(24000 * dauer_s)) / 24000
    werte = (0.3 * np.sin(2 * np.pi * frequenz * t) * 32767).astype("<i2")
    puffer = io.BytesIO()
    with wave.open(puffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(werte.tobytes())
    return puffer.getvalue()


def ton_stereo(dauer_s: float) -> bytes:
    """Eine Aufnahme wie aus einem Video: 48 kHz Stereo, 16 Bit."""
    t = np.arange(int(48000 * dauer_s)) / 48000
    werte = (0.2 * np.sin(2 * np.pi * 150 * t) * 32767).astype("<i2")
    puffer = io.BytesIO()
    with wave.open(puffer, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(np.repeat(werte, 2).tobytes())
    return puffer.getvalue()


class Haeppchen(httpx.AsyncByteStream):
    """Eine Antwort in krummen Teilen, wie sie von der Leitung kommt: mitten im Kopf und mitten im Wert getrennt."""

    def __init__(self, daten: bytes) -> None:
        self.daten = daten

    async def __aiter__(self):
        yield self.daten[:30]
        for i in range(30, len(self.daten), 5001):
            yield self.daten[i:i + 5001]


class ScheinLeitstelle:
    def __init__(self) -> None:
        self.aufrufe: list[tuple[str, str]] = []      # (Stimme oder "klon", Text)
        self.dateien: dict[str, bytes] = {}
        self.uebersetzt = 0
        self.modelle: list[str | None] = []         # das Modell jeder Anfrage ans Sprachmodell (LS-19: immer eins)
        self.gehoert = 0
        self.scheitern_bei: str | None = None          # ein Text, der dieses Wort enthält, scheitert beim Sprechen
        self.dienste: list[str] = []                   # welcher Dienst je Aufruf gefragt war
        self.kann_laufend = True                       # False: ein Klangwerk, das laufenden Ton noch nicht kennt
        self.stroeme: dict[str, bytes] = {}
        self.wechsel: list[tuple[float, float, str]] = []      # wer wann spricht (Sprechertrennung)
        self.getrennt: list[str] = []                  # welcher Dienst je Sprechertrennung gefragt war
        self.rest: bytes | None = None                 # was vom Original ohne Stimme bleibt; None: nichts Hörbares
        self.entfernt = 0                              # wie oft die Stimme aus einer Aufnahme genommen wurde
        self.entfernt_nicht = False                    # der Dienst dafür scheitert
        self.trennt_nicht: set[str] = set()            # diese Dienste scheitern beim Trennen

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/chat/completions":          # Sprachmodell: übersetzt mit "DE: " davor
            daten = json.loads(request.content)
            self.modelle.append(daten.get("model"))
            stuecke = [json.loads(z) for z in daten["messages"][-1]["content"].splitlines() if z.startswith("{")]
            self.uebersetzt += len(stuecke)
            antwort = {"abschnitte": [{"nr": x["nr"], "text": x["text"] if "fremd" in x else f"DE: {x['text']}"}
                                      for x in stuecke]}
            return httpx.Response(200, json={"model": "qwen/qwen3-next-80b", "choices": [
                {"message": {"role": "assistant", "content": json.dumps(antwort)}, "finish_reason": "stop"}]})
        m = re.match(r"^/v1/dienste/([^/]+)/(.*)$", request.url.path)
        if m is None:
            return httpx.Response(404, json={"detail": "nicht da"})
        rest = m.group(2)
        if rest == "tts/voices":
            return httpx.Response(200, json={"speakers": ["serena", "aiden"], "languages": ["german", "english"]})
        if rest.endswith("/strom") and not self.kann_laufend:
            return httpx.Response(404, json={"detail": "nicht da"})
        if rest in ("tts", "tts/clone", "tts/strom", "tts/clone/strom"):
            self.dienste.append(m.group(1))
            if rest in ("tts", "tts/strom"):
                daten = json.loads(request.content)
                text, stimme = daten["text"], daten.get("voice", "(Vorgabe)")     # ohne Stimme die Vorgabe des Dienstes
            else:
                inhalt = request.content.decode("latin-1")
                text = re.search(r'name="text"\r\n\r\n(.*?)\r\n--', inhalt, re.S).group(1).encode("latin-1").decode("utf-8")
                stimme = "klon"
            self.aufrufe.append((stimme, text))
            if self.scheitern_bei and self.scheitern_bei in text:
                return httpx.Response(422, json={"detail": "Sprechdienst lehnt ab"})
            if rest.endswith("/strom"):
                kennung = f"s{len(self.stroeme)}"
                self.stroeme[kennung] = ton(max(0.4, len(text) / 15))
                return httpx.Response(200, json={"strom": kennung, "sample_rate": 24000})
            name = f"t{len(self.dateien)}.wav"
            self.dateien[name] = ton(max(0.4, len(text) / 15))
            return httpx.Response(200, json={"filename": name, "sample_rate": 24000})
        if rest.startswith("tts/strom/") and (roh := self.stroeme.pop(rest.rsplit("/", 1)[1], None)) is not None:
            return httpx.Response(200, stream=Haeppchen(roh), headers={"content-type": "audio/wav"})
        if rest == "speaker/diarize":
            self.getrennt.append(m.group(1))
            if m.group(1) in self.trennt_nicht:
                return httpx.Response(422, json={"detail": "Trenndienst lehnt ab"})
            return httpx.Response(200, json={"turns": [{"start": a, "end": b, "speaker": w} for a, b, w in self.wechsel]})
        if rest == "stimme/entfernen":
            self.entfernt += 1
            if self.entfernt_nicht:
                return httpx.Response(422, json={"detail": "Stimme entfernen lehnt ab"})
            if self.rest:
                self.dateien["rest.wav"] = self.rest
            return httpx.Response(200, json={"stimme": {"filename": "stimme.wav"}, "rest": {"filename": "rest.wav"},
                                             "stimme_db": -20.0, "rest_db": -25.0 if self.rest else None, "rechenzeit_s": 1.0})
        if rest == "speaker/embed":
            zeiten = json.loads(re.search(r'name="segments"\r\n\r\n(.*?)\r\n--', request.content.decode("latin-1"), re.S).group(1))
            return httpx.Response(200, json={"embeddings": [None] * len(zeiten)})
        if rest == "stt":                                       # Hören: der gesprochene Text, dessen Länge am besten passt
            self.gehoert += 1
            roh = request.content[request.content.index(b"RIFF"):]
            with wave.open(io.BytesIO(roh)) as w:
                dauer = w.getnframes() / w.getframerate()
            text = " ".join(t for _, t in self.aufrufe)          # alles Gesprochene, gleichmäßig über die Dauer
            woerter = text.split() or [""]
            schritt = dauer / len(woerter)
            return httpx.Response(200, json={"language": "de", "model": "schein", "segments": [
                {"start": 0.0, "end": dauer, "text": text, "words": [
                    {"word": w, "start": i * schritt, "end": (i + 0.9) * schritt} for i, w in enumerate(woerter)]}]})
        if rest.startswith("tts/audio/") and rest.rsplit("/", 1)[1] in self.dateien:
            return httpx.Response(200, content=self.dateien[rest.rsplit("/", 1)[1]], headers={"content-type": "audio/wav"})
        return httpx.Response(404, json={"detail": "nicht da"})


class Weiche(httpx.AsyncBaseTransport):
    """Leitstelle zum Schein mit echtem Tondienst (rechnet im Test, wie im Betrieb auf dem Mac), alles andere echt oder
    über `andere` (etwa eine nachgestellte Kellerwolke)."""

    def __init__(self, schein: ScheinLeitstelle, ablage: Path | None = None,
                 andere: httpx.AsyncBaseTransport | None = None) -> None:
        self.schein = httpx.MockTransport(schein)
        self.echt = andere or httpx.AsyncHTTPTransport()
        self.ton = Tondienst(ablage or Path(tempfile.mkdtemp(prefix="tondienst-")))

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.host != HOST:
            return await self.echt.handle_async_request(request)
        ziel = self.ton.transport if self.ton.zustaendig(request) else self.schein
        return await ziel.handle_async_request(request)

    async def aclose(self) -> None:
        await self.echt.aclose()
