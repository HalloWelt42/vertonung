"""Der Dienst für andere Apps (etwa Videos zum Nachvertonen): fehlt der Text, transkribiert die Vertonung selbst als
eigenen Auftrag. Warten, Scheitern, Abbrechen, Wiederholen, und dass Warten nie alle Plätze belegt."""

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from appkern.auftraege import AuftragAbgebrochen

from app.arten import DIENST_HOECHSTENS, GLEICHZEITIG
from app.dienst import (DienstSegment, TranskriptionGescheitert, ohne_sprecher, sprecher_erkennen_lassen,
                        transkribieren_lassen, transkript_aus_segmenten)
from app.main import app_bauen
from app.transkription.ablage.transkripte import Transkripte
from app.transkription.arten import TranskribierenEingabe
from app.transkription.modell.transkript import Transkript


class Auftraege:
    def __init__(self, *zustaende: str) -> None:
        self.zustaende, self.eingereiht, self.abgebrochen = list(zustaende), [], []

    async def einreihen(self, art, eingabe, titel=""):
        self.eingereiht.append((art, eingabe, titel))
        return SimpleNamespace(id=f"t{len(self.eingereiht)}")

    async def holen(self, _kennung):
        return SimpleNamespace(zustand=self.zustaende.pop(0), schritt="Hören 1 von 2", fehler="Hördienst nicht erreichbar")

    async def abbrechen(self, kennung):
        self.abgebrochen.append(kennung)


class Lauf:
    """Der wartende Auftrag, soweit das Warten ihn braucht."""

    auftrag_id = "a1"

    def __init__(self, abbruch: bool = False) -> None:
        self.zwischenstand, self.schritte, self.abbruch = {}, [], abbruch

    async def merken(self, **werte):
        self.zwischenstand.update(werte)

    async def pruefen(self):
        if self.abbruch:
            raise AuftragAbgebrochen()

    async def fortschritt(self, _anteil, schritt, phase=None):
        self.schritte.append((phase, schritt))


def teile(auftraege: Auftraege):
    gemerkt = []

    async def merken(auftrag, transkription):
        gemerkt.append((auftrag, transkription))
    return SimpleNamespace(geruest=SimpleNamespace(auftraege=auftraege), gemerkt=gemerkt,
                           einstellungen=SimpleNamespace(schneiden_dienst="klangwerk-hoeren-moss"),
                           dienstablage=SimpleNamespace(transkription_merken=merken))


def eingabe() -> TranskribierenEingabe:
    return TranskribierenEingabe(quelle_id=uuid4(), sprache="en", sprecher="trennung")


async def test_wartet_auf_den_eigenen_auftrag_und_zeigt_seine_schritte():
    a, k = Auftraege("wartet", "laeuft", "fertig"), Lauf()
    t = teile(a)
    await transkribieren_lassen(t, k, eingabe(), "Folge 12", takt_s=0)
    assert [(art, titel) for art, _, titel in a.eingereiht] == [("transkribieren", "Folge 12")]
    assert k.schritte == [("transkribieren", "Hören 1 von 2")] * 2
    assert k.zwischenstand["transkription"] == "t1" and t.gemerkt == [("a1", "t1")]


async def test_nach_neustart_kein_zweites_transkribieren():
    a, k = Auftraege("fertig"), Lauf()
    k.zwischenstand["transkription"] = "t9"
    await transkribieren_lassen(teile(a), k, eingabe(), "Folge 12", takt_s=0)
    assert a.eingereiht == []


async def test_gescheitert_nennt_die_ursache_und_wiederholen_beginnt_neu():
    a, k = Auftraege("laeuft", "fehler", "fertig"), Lauf()
    t = teile(a)
    with pytest.raises(TranskriptionGescheitert, match="Hördienst nicht erreichbar"):
        await transkribieren_lassen(t, k, eingabe(), "Folge 12", takt_s=0)
    await transkribieren_lassen(t, k, eingabe(), "Folge 12", takt_s=0)
    assert len(a.eingereiht) == 2


async def test_abbrechen_beendet_auch_das_transkribieren():
    a = Auftraege("laeuft")
    with pytest.raises(AuftragAbgebrochen):
        await transkribieren_lassen(teile(a), Lauf(abbruch=True), eingabe(), "Folge 12", takt_s=0)
    assert a.abgebrochen == ["t1"]


def mit_protokoll(auftraege: Auftraege):
    t, t.eintraege = teile(auftraege), []

    async def eintragen(ereignis, text, **_):
        t.eintraege.append((ereignis, text))
    t.geruest.protokoll = SimpleNamespace(eintragen=eintragen)
    return t


async def test_sprecher_im_mitgeschickten_text_erkennen():
    a, k = Auftraege("laeuft", "fertig", "fertig"), Lauf()
    t, transkript = mit_protokoll(a), uuid4()
    await sprecher_erkennen_lassen(t, k, transkript, "Folge 12", None, takt_s=0)
    await sprecher_erkennen_lassen(t, k, transkript, "Folge 12", None, takt_s=0)      # nach einem Neustart nicht noch einmal
    assert [(art, e.transkript_id, e.weg) for art, e, _ in a.eingereiht] == [("sprecher_erkennen", transkript, "trennung")]
    assert t.eintraege == [] and t.gemerkt == []                         # der Sender bekommt sein eigenes Transkript nicht zurück


async def test_ohne_sprechererkennung_geht_die_vertonung_weiter():
    a = Auftraege("fehler")
    t = mit_protokoll(a)
    await sprecher_erkennen_lassen(t, Lauf(), uuid4(), "Folge 12", None, takt_s=0)
    assert t.eintraege == [("dienst.ohne_sprecher", "Folge 12: Hördienst nicht erreichbar")]


def test_mitgeschickter_text_kennt_seine_sprecher_oder_nicht():
    def roh(*sprecher):
        return transkript_aus_segmenten("F", uuid4(), "/F.m4a", [DienstSegment(start=i, ende=i + 1, text="Ja.", sprecher=s)
                                                                 for i, s in enumerate(sprecher)], "en", "TubeVault")
    ohne, mit = (Transkript.model_validate_json(roh(*x)).model_dump(mode="json") for x in ((None, None), ("Anna", "Ben")))
    assert ohne_sprecher(ohne) and not ohne_sprecher(mit)


def test_wartende_dienstauftraege_belegen_nie_alle_plaetze(tmp_path: Path):
    auftraege = app_bauen(tmp_path / "daten").state.geruest.auftraege
    assert auftraege.gleichzeitig == GLEICHZEITIG > DIENST_HOECHSTENS >= 1


def test_was_andere_apps_schicken_steht_nicht_im_verzeichnis():
    t = Transkripte(lambda: None, ausgenommen=("Dienst",))
    zweig = "Apps/Vertonung"
    assert t.gehoert_dazu(f"{zweig}/Aufnahmen/Runde.transkript.json", zweig)
    assert t.gehoert_dazu(f"{zweig}/Dienstreise/Runde.transkript.json", zweig)
    assert not t.gehoert_dazu(f"{zweig}/Dienst/TubeVault/Folge.transkript.json", zweig)
    assert not t.gehoert_dazu("Apps/Vertonung2/Aufnahmen/Runde.transkript.json", zweig)
