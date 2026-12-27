"""Dienstablage: fällig ist nur, was nicht bleiben soll und dessen Frist um ist."""

from datetime import UTC, datetime
from uuid import uuid4

from appkern.datenbank import Datenbank

from app.dienstablage import FRIST, DienstAblage


async def test_faellig_nur_nicht_behalten_nach_der_frist(tmp_path):
    db = Datenbank(tmp_path / "d.sqlite")
    await db.oeffnen()
    try:
        d = DienstAblage(db)
        await d.einrichten()
        await d.eintragen("a1", uuid4(), "Nachvertoner", behalten=False)
        await d.eintragen("a2", uuid4(), "Nachvertoner", behalten=True)
        plan = uuid4()
        await d.plan_merken("a1", plan)
        assert (await d.eine("a1")).transkription is None
        await d.transkription_merken("a1", "auftrag-1")
        assert (await d.eine("a1")).transkription == "auftrag-1"
        assert await d.faellige() == []
        spaeter = datetime.now(UTC) + FRIST * 1.01
        assert [(a.auftrag_id, a.plan_id) for a in await d.faellige(spaeter)] == [("a1", plan)]
        await d.austragen("a1")
        assert await d.faellige(spaeter) == [] and await d.eine("a1") is None and (await d.eine("a2")).behalten
    finally:
        await db.schliessen()


async def test_wer_fortsetzt_uebernimmt_aufnahme_plan_und_transkript(tmp_path):
    """TV-21: Der neue Auftrag führt weiter, was dem alten gehörte; ein zweites Übergeben ändert nichts."""
    db = Datenbank(tmp_path / "d.sqlite")
    await db.oeffnen()
    try:
        d = DienstAblage(db)
        await d.einrichten()
        haupt, plan = uuid4(), uuid4()
        await d.eintragen("alt", haupt, "Nachvertoner", behalten=False)
        await d.plan_merken("alt", plan)
        await d.transkription_merken("alt", "t1")
        vorher = (await d.eine("alt")).frist_bis
        for _ in range(2):
            await d.uebergeben("alt", "neu")
        a = await d.eine("neu")
        assert await d.eine("alt") is None
        assert (a.haupt_id, a.plan_id, a.transkription, a.app, a.behalten) == (haupt, plan, "t1", "Nachvertoner", False)
        assert a.frist_bis > vorher
    finally:
        await db.schliessen()
