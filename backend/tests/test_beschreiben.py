"""Aufträge in Worten: was die Seite Aufträge zu Dienst, Vertonen und Transkribieren zeigt (HELF-657)."""

from app import beschreiben


def worte(angaben):
    return {(a.abschnitt, a.titel): a.text for a in angaben}


def test_ein_video_einer_anderen_app():
    w = worte(beschreiben.dienst({"von": "admin über Sammlung", "name": "Rundgang", "ausgangssprache": "en", "sprache": "de",
                                  "stimme": {"art": "katalog", "name": "Thorsten"}, "stimmen": "fest"},
                                 {"dauer_s": 3725.4, "abschnitte": 40, "ersatz": 0, "pfad": "Dienst/Rundgang.m4a"}))
    assert w[("eingabe", "Sprache")] == "Englisch nach Deutsch" and w[("eingabe", "Stimme")] == "Thorsten"
    assert w[("ergebnis", "Dauer")] == "1:02:05" and w[("ergebnis", "Liegt in")] == "Dienst/Rundgang.m4a"
    assert ("ergebnis", "Ersatzstimme") not in w


def test_unbekannte_sprache_und_originalstimmen():
    w = worte(beschreiben.dienst({"name": "x", "sprache": "de", "stimmen": "original"}, None))
    assert w[("eingabe", "Sprache")] == "erkennen nach Deutsch" and w[("eingabe", "Stimme")] == "aus der Aufnahme"


def test_transkribieren_laesst_leeres_weg():
    w = worte(beschreiben.transkribieren({"name": "Notiz", "sprache": None, "sprecher": "trennung"}, {"dauer_s": 61, "segmente": 3, "sprecher": 0}))
    assert w == {("eingabe", "Aufnahme"): "Notiz", ("eingabe", "Sprache"): "erkennen", ("eingabe", "Sprecher"): "Mit Sprechertrennung",
                 ("ergebnis", "Dauer"): "01:01", ("ergebnis", "Beiträge"): "3"}
