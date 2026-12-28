"""TubeVault als Quelle: seine Videos mit ihren Tonspuren. TubeVault bleibt die einzige Wahrheit dafür, hier liegt keine
Kopie; jede Änderung geht über seine Schnittstelle und ist damit in beiden Apps dieselbe.

Adresse in den Einstellungen (Verbindungen). Ist sie leer, gibt es diese Quelle nicht; antwortet TubeVault nicht, zeigt die
Liste die eigenen Vertonungen und sagt, was fehlt."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import httpx

from appkern.app import NICHT_EINGERICHTET, Verbindung

from ..zeitachse import Satz, Wechsel, Zeitachse
from .modell import Auswahl, Geaendert, Lauf, NeuVertonen, QuelleStand, Schritt, Tonspur, Vertonung, Zustand
from .quelle import GibtEsNicht, NichtMoeglich

if TYPE_CHECKING:
    from ..teile import Teile

ZUSTAND: dict[str, Zustand] = {"working": "laeuft", "queued": "wartet", "new": "neu", "rest": "reste", "done": "erledigt"}
SCHRITTSTAND = {"done": "fertig", "current": "laeuft", "pending": "offen"}
SCHALTER = "dub.processing_enabled"
SEITE = 500
FRIST = httpx.Timeout(15.0, connect=5.0)


class TubeVaultFehler(Exception):
    """TubeVault antwortet nicht oder lehnt ab; der Text ist für Menschen."""


def _zeit(wert: str | None) -> datetime | None:
    return datetime.fromisoformat(wert).replace(tzinfo=UTC) if wert else None


def _spur(t: dict[str, Any]) -> Tonspur:
    return Tonspur(id=str(t["id"]), stimme=t.get("voice") or "", standard=t["is_default"], hintergrund=t.get("background"),
                   version=t.get("version"), groesse=t.get("file_size"), dauer_s=t.get("duration"), datum=_zeit(t.get("created_at")))


def _lauf(auftrag: dict[str, Any], laufend: dict[str, Any] | None) -> Lauf:
    return Lauf(fortschritt=auftrag.get("progress"), schritt=(laufend or {}).get("activity") or auftrag.get("note") or "",
                stimme=auftrag.get("voice") or "",
                schritte=[Schritt(kennung=s["key"], titel=s["label"], stand=SCHRITTSTAND[s["state"]], prozent=s.get("percent"))
                          for s in (laufend or {}).get("steps") or []])


def _vertonung(v: dict[str, Any], laufende: dict[str, dict[str, Any]], adresse: str) -> Vertonung:
    zustand = ZUSTAND[v["state"]]
    auftrag = v.get("request")
    return Vertonung(
        id=f"tubevault:{v['video_id']}", quelle="tubevault", name=v.get("title") or v["video_id"], zusatz=v.get("channel_name") or "",
        art="video", zustand=zustand, datum=_zeit(v.get("date")), dauer_s=v.get("duration"),
        spuren=[_spur(t) for t in v["tracks"]], groesse=v["bytes"], pfad=v.get("folder") or "", grund=v.get("failure") or "",
        lauf=_lauf(auftrag, laufende.get(v["video_id"])) if auftrag and zustand in ("laeuft", "wartet") else None,
        bild=True, seite=f"{adresse}/watch/{v['video_id']}")


def _zeitachse(z: dict[str, Any]) -> Zeitachse:
    def kurve(k: dict[str, Any] | None) -> list[int] | None:
        return k["values"] if k else None

    return Zeitachse(
        revision=z["revision"], dauer_s=z["duration"], sprecher=z["speakers"], original=kurve(z["original"]),
        hintergrund=kurve(z["background"]), deutsch=kurve(z["dub"]),
        wechsel=[Wechsel(von=w["start"], bis=w["end"], sprecher=w["speaker"], text=w["text"]) for w in z["turns"]],
        saetze=[Satz(nr=s["nr"], von=s["start"], bis=s["end"], sprecher=s["speaker"], text=s["text"], original=s["original"],
                     gesprochen=s["spoken"], original_s=s["original_seconds"], platz_s=s["room_seconds"],
                     normal_s=s["natural_seconds"], faktor=s["speed"]) for s in z["sentences"]])


class TubeVault:
    kennung, titel = "tubevault", "TubeVault"

    def __init__(self, teile: Teile, transport: Callable[[], httpx.AsyncBaseTransport | None] = lambda: None) -> None:
        self.teile = teile
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._stand: tuple[str, ...] | None = None           # wofür der Client gebaut ist: Adresse, Zertifikatsstelle, Schlüssel

    @property
    def adresse(self) -> str:
        return self.teile.einstellungen.tubevault_adresse.strip().rstrip("/")

    @property
    def _schluessel(self) -> str:
        """Im Heimnetz steht TubeVault hinter der gemeinsamen Anmeldung. Programme weisen sich dort mit dem Schlüssel ihrer
        App in der Kellerwolke aus; er geht nur über HTTPS hinaus."""
        return self.teile.einstellungen.kellerwolke_schluessel.get_secret_value() if self.adresse.startswith("https://") else ""

    async def client(self) -> httpx.AsyncClient:
        schluessel = self._schluessel
        stand = (self.adresse, self.teile.einstellungen.ca_datei, schluessel)
        if self._client is None or self._stand != stand:
            await self.schliessen()
            transport = self._transport()
            pruefung = self.teile.geruest.tls_pruefung() if transport is None else True
            self._client = httpx.AsyncClient(base_url=self.adresse, timeout=FRIST, verify=pruefung, transport=transport,
                                             headers={"Authorization": f"Bearer {schluessel}"} if schluessel else None)
            self._stand = stand
        return self._client

    async def schliessen(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _fragen(self, art: str, pfad: str, **mehr: Any) -> Any:
        if not self.adresse:
            raise TubeVaultFehler("TubeVault ist nicht eingerichtet (Einstellungen, Verbindungen)")
        try:
            r = await (await self.client()).request(art, pfad, **mehr)
        except httpx.InvalidURL as f:
            raise TubeVaultFehler("Die Adresse von TubeVault stimmt nicht (Einstellungen, Verbindungen)") from f
        except httpx.HTTPError as f:
            raise TubeVaultFehler(f"TubeVault antwortet nicht ({type(f).__name__})") from f
        if r.status_code == 404:
            raise GibtEsNicht("In TubeVault gibt es das nicht mehr")
        if r.is_error:
            try:
                grund = r.json().get("detail")
            except ValueError:
                grund = None
            raise TubeVaultFehler(f"TubeVault: {grund if isinstance(grund, str) else f'Fehler {r.status_code}'}")
        return r.json()

    async def inhalt(self, pfad: str, kopf: dict[str, str]) -> httpx.Response:
        """Bild oder Ton zum Durchreichen, noch ungelesen; wer ihn holt, schließt ihn."""
        if not self.adresse:
            raise GibtEsNicht("TubeVault ist nicht eingerichtet")
        try:
            client = await self.client()
            r = await client.send(client.build_request("GET", pfad, headers=kopf, timeout=httpx.Timeout(60.0, connect=5.0)),
                                  stream=True, follow_redirects=True)
        except httpx.InvalidURL as f:
            raise TubeVaultFehler("Die Adresse von TubeVault stimmt nicht (Einstellungen, Verbindungen)") from f
        except httpx.HTTPError as f:
            raise TubeVaultFehler(f"TubeVault antwortet nicht ({type(f).__name__})") from f
        if r.status_code >= 400 and r.status_code != 416:
            await r.aclose()
            raise GibtEsNicht("In TubeVault gibt es das nicht mehr")
        return r

    async def eingerichtet(self) -> bool:
        return bool(self.adresse)

    async def pruefen(self) -> Verbindung:
        """Für die Lampe der Verbindungen."""
        if not self.adresse:
            return Verbindung(name=self.titel, ok=False, meldung=NICHT_EINGERICHTET)
        try:
            an = (await self._fragen("GET", "/api/dubbing/status"))["enabled"]
        except (TubeVaultFehler, GibtEsNicht) as f:
            return Verbindung(name=self.titel, ok=False, adresse=self.adresse, meldung=str(f))
        return Verbindung(name=self.titel, ok=True, adresse=self.adresse, meldung="" if an else "Vertonung dort ausgeschaltet")

    async def _uebersicht(self) -> dict[str, Any]:
        return await self._fragen("GET", "/api/dubbing/overview")

    async def alle(self) -> tuple[list[Vertonung], QuelleStand]:
        stand = QuelleStand(kennung=self.kennung, titel=self.titel)
        try:
            uebersicht = await self._uebersicht()
            laufende = {x["request"]["video_id"]: x for x in uebersicht["running"]}
            videos: list[dict[str, Any]] = []
            while True:
                seite = await self._fragen("GET", "/api/dubbing/videos", params={"offset": len(videos), "limit": SEITE})
                videos += seite["items"]
                if not seite["items"] or len(videos) >= seite["total"]:
                    break
        except (TubeVaultFehler, GibtEsNicht) as f:
            return [], stand.model_copy(update={"ok": False, "meldung": str(f)})
        gesehen = uebersicht["worker"]
        meldung = "" if gesehen["online"] or not videos else "Der Nachvertoner meldet sich nicht, neue Aufträge bleiben liegen"
        return ([_vertonung(v, laufende, self.adresse) for v in videos],
                stand.model_copy(update={"angehalten": not uebersicht["processing"], "ok": not meldung, "meldung": meldung}))

    async def eine(self, kennung: str) -> Vertonung | None:
        try:
            v = await self._fragen("GET", f"/api/dubbing/videos/{kennung}")
        except GibtEsNicht:
            return None
        laufende = {x["request"]["video_id"]: x for x in (await self._uebersicht())["running"]} if v["state"] == "working" else {}
        return _vertonung(v, laufende, self.adresse)

    async def _auftrag(self, kennung: str) -> dict[str, Any]:
        auftrag = (await self._fragen("GET", f"/api/dubbing/videos/{kennung}")).get("request")
        if not auftrag:
            raise NichtMoeglich("Zu diesem Video gibt es keinen Auftrag")
        return auftrag

    async def erledigen(self, kennungen: list[str], erledigt: bool) -> list[str]:
        return (await self._fragen("POST", "/api/dubbing/videos/check", json={"video_ids": kennungen, "done": erledigt}))["video_ids"]

    async def loeschen(self, kennungen: list[str]) -> Geaendert:
        return Geaendert(ids=(await self._fragen("POST", "/api/dubbing/videos/remove", json={"video_ids": kennungen}))["video_ids"])

    async def abbrechen(self, kennung: str) -> None:
        await self._fragen("POST", f"/api/dubbing/requests/{(await self._auftrag(kennung))['id']}/cancel")

    async def erneut(self, kennung: str) -> None:
        await self._fragen("POST", f"/api/dubbing/requests/{(await self._auftrag(kennung))['id']}/retry")

    async def neu_vertonen(self, kennung: str, wunsch: NeuVertonen) -> None:
        antwort = await self._fragen("POST", "/api/dubbing/requests", json={
            "video_id": kennung, "voice": wunsch.stimme, "subtitles": wunsch.untertitel, "background": wunsch.hintergrund})
        if not antwort["queued"]:
            raise NichtMoeglich(antwort.get("reason") or "TubeVault nimmt den Auftrag nicht an")

    async def auswahl(self, kennung: str) -> Auswahl:
        a = await self._fragen("GET", "/api/dubbing/voices")
        return Auswahl(stimmen=a["voices"], stimme=a.get("default"), untertitel=a.get("subtitles") or "any")

    async def spur_loeschen(self, kennung: str, spur: str) -> None:
        await self._fragen("DELETE", f"/api/videos/{kennung}/audio-tracks/{int(spur)}")

    async def spur_als_standard(self, kennung: str, spur: str) -> None:
        await self._fragen("POST", f"/api/videos/{kennung}/audio-tracks/{int(spur)}/default")

    async def zeitachse(self, kennung: str) -> Zeitachse | None:
        z = await self._fragen("GET", f"/api/dubbing/requests/{(await self._auftrag(kennung))['id']}/timeline")
        return _zeitachse(z) if z else None

    async def anhalten(self, angehalten: bool) -> None:
        await self._fragen("PUT", f"/api/settings/{SCHALTER}", json={"value": "false" if angehalten else "true"})
