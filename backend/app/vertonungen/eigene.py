"""Eigene Vertonungen: die Pläne aus dem Verzeichnis samt ihren Aufträgen, dazu Aufnahmen, die andere Apps gerade
vertonen lassen. Was eine andere Quelle selbst zeigt (Dienstaufträge mit Bezug), steht hier nicht noch einmal."""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING
from uuid import UUID

from appkern.auftraege import Auftrag
from appkern.kellerwolke import KellerwolkeFehler, NichtGefunden

from ..ablage import orte
from ..ablage.stimmen import KeineKellerwolke
from ..dienstablage import Ablage
from ..verzeichnis import Eintrag
from ..zeitachse import Zeitachse
from .modell import Auswahl, Geaendert, Lauf, Misslungen, NeuVertonen, QuelleStand, Schritt, Tonspur, Vertonung
from .quelle import GibtEsNicht, NichtMoeglich

if TYPE_CHECKING:
    from ..teile import Teile

ARTEN = ("vertonen", "dienst_vertonen")
OFFEN = ("laeuft", "wartet")
GESCHEITERT = {"fehler": "Gescheitert", "abgebrochen": "Abgebrochen", "unterbrochen": "Durch einen Neustart unterbrochen"}
# Schritt, Titel, Phasen des Auftrags, ab diesem Fortschritt (arten.plan_ausfuehren)
SCHRITTE = (("transkript", "Transkript", ("vorbereiten", "transkribieren"), 0.0), ("uebersetzen", "Übersetzen", ("uebersetzen",), 0.02),
            ("sprechen", "Sprechen", ("sprechen",), 0.22), ("mischen", "Mischen", ("hintergrund",), 0.92),
            ("speichern", "Speichern", ("ablegen",), 0.97))


def schritte(a: Auftrag) -> list[Schritt]:
    if a.zustand != "laeuft":
        return []
    jetzt = next((i for i, (_, _, phasen, _) in enumerate(SCHRITTE) if a.phase in phasen), 0)
    aus = []
    for i, (kennung, titel, _, ab) in enumerate(SCHRITTE):
        prozent = None
        if i == jetzt and a.fortschritt is not None:
            bis = SCHRITTE[i + 1][3] if i + 1 < len(SCHRITTE) else 1.0
            prozent = round(100 * min(max((a.fortschritt - ab) / (bis - ab), 0.0), 1.0))
        aus.append(Schritt(kennung=kennung, titel=titel, stand="fertig" if i < jetzt else "laeuft" if i == jetzt else "offen",
                           prozent=prozent))
    return aus


def _plan_id(a: Auftrag, ablagen: dict[str, Ablage]) -> str | None:
    if a.art == "vertonen":
        return str(a.eingabe.get("plan_id"))
    ablage = ablagen.get(a.id)
    return str(ablage.plan_id) if ablage and ablage.plan_id else None


def _aus_plan(e: Eintrag, auftrag: Auftrag | None) -> Vertonung:
    lauf, grund = None, ""
    if auftrag is not None and auftrag.zustand in OFFEN:
        zustand, datum = auftrag.zustand, auftrag.begonnen_am or auftrag.erstellt_am
        lauf = Lauf(fortschritt=auftrag.fortschritt, schritt=auftrag.schritt, schritte=schritte(auftrag))
    elif e.ergebnis_id is None:
        zustand, datum = "reste", e.geaendert_am
        grund = (auftrag.fehler or GESCHEITERT.get(auftrag.zustand, "") if auftrag else "") or "Noch nicht gesprochen"
    else:
        zustand, datum = "erledigt" if e.erledigt_am else "neu", e.ergebnis_am or e.geaendert_am
    stimmen = ", ".join(dict.fromkeys(r.stimme for r in e.rollen))
    spuren = [Tonspur(id=str(e.ergebnis_id), stimme=stimmen, standard=True, groesse=e.ergebnis_groesse, dauer_s=e.dauer_s,
                      datum=e.ergebnis_am or e.geaendert_am)] if e.ergebnis_id else []
    if lauf:
        lauf.stimme = stimmen
    return Vertonung(id=f"eigen:{e.id}", quelle="eigen", name=e.name, zusatz=e.haupt_pfad.rpartition("/")[2], art=e.art,
                     zustand=zustand, datum=datum, dauer_s=e.dauer_s, spuren=spuren, groesse=e.ergebnis_groesse or 0,
                     pfad=(e.ergebnis_pfad or e.haupt_pfad).rpartition("/")[0], grund=grund.strip().split("\n")[0], lauf=lauf,
                     plan_id=e.id, anfrage_id=e.anfrage_id, offen=e.offen, hinweise=e.hinweise)


def _aus_auftrag(a: Auftrag) -> Vertonung:
    """Eine andere App lässt vertonen, und es gibt noch keinen Plan."""
    return Vertonung(id=f"eigen:auftrag-{a.id}", quelle="eigen", name=str(a.eingabe.get("name") or a.titel), zusatz=a.von,
                     art="zeitgenau", zustand=a.zustand, datum=a.begonnen_am or a.erstellt_am,
                     lauf=Lauf(fortschritt=a.fortschritt, schritt=a.schritt, schritte=schritte(a)))


class Eigene:
    kennung, titel = "eigen", "Vertonung"

    def __init__(self, teile: Teile) -> None:
        self.teile = teile

    async def eingerichtet(self) -> bool:
        return True

    async def _auftraege(self) -> list[Auftrag]:
        """Offene und beendete, das Neueste zuerst."""
        aus: list[Auftrag] = []
        for art in ARTEN:
            aus += (await self.teile.geruest.auftraege.liste(art=art, grenze=500)).eintraege
        return sorted(aus, key=lambda a: a.erstellt_am, reverse=True)

    async def _stand(self) -> list[tuple[Vertonung, Auftrag | None]]:
        ablagen = {a.auftrag_id: a for a in await self.teile.dienstablage.alle()}
        fremde_plaene = {str(a.plan_id) for a in ablagen.values() if a.bezug}
        je_plan: dict[str, Auftrag] = {}
        aus: list[tuple[Vertonung, Auftrag | None]] = []
        for a in await self._auftraege():
            plan = _plan_id(a, ablagen)
            if plan:
                bisher = je_plan.get(plan)
                if bisher is None or (bisher.zustand not in OFFEN and a.zustand in OFFEN):
                    je_plan[plan] = a
            elif a.zustand in OFFEN and not (ablagen.get(a.id) and ablagen[a.id].bezug):
                aus.append((_aus_auftrag(a), a))
        for e in await self.teile.verzeichnis.alle():
            if str(e.id) not in fremde_plaene:
                aus.append((_aus_plan(e, je_plan.get(str(e.id))), je_plan.get(str(e.id))))
        return aus

    async def alle(self) -> tuple[list[Vertonung], QuelleStand]:
        return [v for v, _ in await self._stand()], QuelleStand(kennung=self.kennung, titel=self.titel)

    async def _finden(self, kennung: str) -> tuple[Vertonung, Auftrag | None]:
        gefunden = next(((v, a) for v, a in await self._stand() if v.id == f"eigen:{kennung}"), None)
        if gefunden is None:
            raise GibtEsNicht("Diese Vertonung gibt es nicht mehr")
        return gefunden

    async def eine(self, kennung: str) -> Vertonung | None:
        try:
            return (await self._finden(kennung))[0]
        except GibtEsNicht:
            return None

    async def erledigen(self, kennungen: list[str], erledigt: bool) -> list[str]:
        gesucht = set(kennungen)
        treffer = [str(v.plan_id) for v, _ in await self._stand()
                   if str(v.plan_id) in gesucht and v.zustand == ("neu" if erledigt else "erledigt")]
        await self.teile.verzeichnis.erledigen(treffer, erledigt)
        return treffer

    async def loeschen(self, kennungen: list[str]) -> Geaendert:
        gesucht, ergebnis = set(kennungen), Geaendert(ids=[])
        for v, auftrag in await self._stand():
            kennung = v.id.partition(":")[2]
            if kennung not in gesucht or v.zustand == "laeuft":
                continue
            try:
                if v.zustand == "wartet" and auftrag is not None:
                    await self.teile.geruest.auftraege.abbrechen(auftrag.id)      # nur der Auftrag, der Plan bleibt
                elif v.plan_id is not None:
                    await self._wegraeumen(v.plan_id, v.anfrage_id)
                ergebnis.ids.append(kennung)
            except (KellerwolkeFehler, KeineKellerwolke) as f:
                ergebnis.misslungen.append(Misslungen(id=kennung, name=v.name, meldung=str(f)))
        return ergebnis

    async def _wegraeumen(self, plan_id: UUID, anfrage: UUID | None) -> None:
        """Plan und gesprochener Ton in den Papierkorb der Kellerwolke, dazu ein Text, den die App selbst angelegt hat.
        Eine Aufnahme oder ein Dokument des Nutzers bleibt, wo es ist."""
        e = await self.teile.verzeichnis.eintrag(plan_id)
        if e is None:
            return
        kw = self.teile.zugang(anfrage)
        dienst = next((a for a in await self.teile.dienstablage.alle() if a.plan_id == plan_id), None)
        if dienst is not None:                       # von einer App geschickt: Aufnahme samt allem, was daneben liegt
            await self.teile.dienst_wegraeumen(dienst)
            return
        eigener_text = e.haupt_pfad.startswith(orte.ort((await kw.ich()).zweig, orte.TEXTE) + "/")
        for knoten in (e.haupt_id,) if eigener_text else (e.ergebnis_id, e.id):      # Begleiter gehen mit ihrer Hauptdatei
            if knoten is None:
                continue
            try:
                await kw.loeschen(knoten)
            except NichtGefunden:
                pass                                 # schon von Hand gelöscht
        await self.teile.verzeichnis.entfernen(plan_id)
        shutil.rmtree(self.teile.speicher(plan_id), ignore_errors=True)

    async def abbrechen(self, kennung: str) -> None:
        _, auftrag = await self._finden(kennung)
        if auftrag is None or auftrag.zustand not in OFFEN:
            raise NichtMoeglich("Hier läuft nichts mehr")
        await self.teile.geruest.auftraege.abbrechen(auftrag.id)

    async def erneut(self, kennung: str) -> None:
        v, auftrag = await self._finden(kennung)
        if auftrag is not None and auftrag.zustand in GESCHEITERT:
            dienst = await self.teile.dienstablage.eine(auftrag.id)
            await (self.teile.dienst_fortsetzen(dienst) if dienst else self.teile.geruest.auftraege.wiederholen(auftrag.id))
        else:
            await self.neu_vertonen(kennung, NeuVertonen())

    async def neu_vertonen(self, kennung: str, wunsch: NeuVertonen) -> None:
        """Den Plan noch einmal ausführen; gesprochen wird nur, was sich geändert hat. Die Stimme wählt man im Plan."""
        from ..arten import VertonenEingabe          # spät: arten kennt die Teile

        v, auftrag = await self._finden(kennung)
        if v.plan_id is None or (auftrag is not None and auftrag.zustand in OFFEN):
            raise NichtMoeglich("Diese Vertonung läuft schon")
        await self.teile.geruest.auftraege.einreihen("vertonen", VertonenEingabe(plan_id=v.plan_id, anfrage_id=v.anfrage_id), titel=v.name)

    async def auswahl(self, kennung: str) -> Auswahl:
        return Auswahl()

    async def spur_loeschen(self, kennung: str, spur: str) -> None:
        """Eine eigene Vertonung hat genau eine Tonspur: mit ihr geht alles."""
        v, _ = await self._finden(kennung)
        if v.zustand in OFFEN:
            raise NichtMoeglich("Erst abbrechen")
        if v.plan_id is not None:
            await self._wegraeumen(v.plan_id, v.anfrage_id)

    async def spur_als_standard(self, kennung: str, spur: str) -> None:
        return None                                  # es gibt nur eine

    async def zeitachse(self, kennung: str) -> Zeitachse | None:
        v, auftrag = await self._finden(kennung)
        plan_id = v.plan_id
        if plan_id is None and auftrag is not None:
            ablage = await self.teile.dienstablage.eine(auftrag.id)
            plan_id = ablage.plan_id if ablage else None
        return await self.teile.zeitachse(plan_id, v.anfrage_id) if plan_id else None

    async def anhalten(self, angehalten: bool) -> None:
        raise NichtMoeglich("Eigene Vertonungen lassen sich nur abbrechen")
