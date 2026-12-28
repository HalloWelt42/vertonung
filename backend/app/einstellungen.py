"""Einstellungen der Vertonung. Kellerwolke, Leitstelle und weitere Konten bringt das Gerüst mit; hier kommen die der
Vertonung dazu. Die Seite Einstellungen der Oberfläche entsteht daraus von selbst."""

from typing import Literal

from pydantic import Field, field_validator

from appkern.app import Grundeinstellungen
from appkern.app.einstellungen import SYSTEM

from .transkription.einstellungen import TranskriptionsEinstellungen

SPRECHEN = {"gruppe": "Sprechen"}
EINPASSEN = {"gruppe": "Einpassen"}
HINTERGRUND = {"gruppe": "Hintergrund"}
MODELLE = {"gruppe": "Modelle & Dienste"}
ERGEBNIS = {"gruppe": "Ergebnis"}
STIMMEN = {"gruppe": "Stimmen"}
VERBINDUNGEN = {"gruppe": "Verbindungen", "bereich": SYSTEM}

SPRACHEN = {"de": "Deutsch", "en": "Englisch", "fr": "Französisch", "es": "Spanisch", "it": "Italienisch"}
Sprache = Literal["de", "en", "fr", "es", "it"]
Format = Literal["mp3", "wav", "flac", "ogg"]
# Freigabe privater Stimmen als Liste von Paaren (Appkern): je Eintrag "app" (alle) oder "app:<Kennung der Stimme>"
FREIGABE = {"erstes": "App", "zweites": "Stimme", "leer": "alle privaten Stimmen"}
NUR_EINZELN = "medienpool"      # bekommt nie alle privaten Stimmen (keine Stimmen von Freunden im Spiel)
# Modell zum Übersetzen ab Werk; die Vertonung schickt immer ein Modell mit (LS-19: die Leitstelle wählt nie selbst)
UEBERSETZEN_VORGABE = "qwen/qwen3-next-80b"
FORMATE = {"mp3": "MP3 mono 24 kHz", "wav": "WAV mono 24 kHz", "flac": "FLAC mono 24 kHz", "ogg": "OGG Opus mono 24 kHz"}


class AppEinstellungen(TranskriptionsEinstellungen, Grundeinstellungen):
    sprache: Sprache = Field("de", title="Sprache", json_schema_extra={**SPRECHEN, "beschriftungen": SPRACHEN},
                             description="In welcher Sprache gesprochen wird; Vorgabe für neue Vertonungen.")
    stimme_vorgabe: str = Field("", title="Standardstimme", json_schema_extra=SPRECHEN,
                                description="Feste Stimme des Sprechdienstes für neue Vertonungen und Rollen ohne eigene "
                                            "Stimme. Leer: die Vorgabe des Sprechdienstes.")
    ersatzstimme: str = Field("", title="Ersatzstimme", json_schema_extra=SPRECHEN,
                              description="Spricht ein Stück, wenn die gewählte Stimme dreimal scheitert; im Bericht vermerkt. "
                                          "Nie bleibt etwas stumm. Leer: die Vorgabe des Sprechdienstes.")
    dienst_sprechen: str = Field("klangwerk-sprechen", title="Sprechen", json_schema_extra=MODELLE,
                                 description="Spricht mit den festen Stimmen des Katalogs.")
    dienst_klonen: str = Field("klangwerk-klonen", title="Klonstimmen", json_schema_extra=MODELLE,
                               description="Spricht mit einer Stimme nach ihrer Referenzprobe.")
    dienst_klonen_laufend: str = Field("klangwerk-klonen-8bit", title="Klonstimmen im Gespräch", json_schema_extra=MODELLE,
                                       description="Spricht für Apps, die beim ersten Ton schon abspielen (Gespräch mit dem "
                                                   "Assistenten). Er muss schneller rechnen, als gesprochen wird, sonst "
                                                   "stockt die Wiedergabe.")
    sprechplaetze: int = Field(2, ge=1, le=4, title="Gleichzeitig sprechen", json_schema_extra={**SPRECHEN, "einheit": "Rechner"},
                               description="Auf so vielen Rechnern spricht eine Vertonung höchstens zugleich. Jeder holt sich "
                                           "den nächsten Abschnitt, sobald er frei ist, der schnellere macht also mehr. "
                                           "1: alles nacheinander.")
    dienst_hoeren: str = Field("klangwerk-hoeren", title="Transkribieren", json_schema_extra=MODELLE,
                               description="Macht aus Ton Text mit Wortzeiten: für Transkripte und Notizen, für den "
                                           "Referenztext einer Stimme und zum Prüfen der Aussprache.")
    dienst_ton: str = Field("klangwerk-ton", title="Ton bearbeiten", json_schema_extra=MODELLE,
                            description="Misst, blendet, staucht, mischt und kodiert jeden Ton der Vertonung. Gerechnet wird "
                                        "auf dem Mac, nie hier.")
    aussprache_pruefen: bool = Field(True, title="Aussprache prüfen", json_schema_extra=SPRECHEN,
                                     description="Jeder neu gesprochene Abschnitt wird zurückgehört und Wort für Wort mit "
                                                 "dem Text verglichen; Abweichungen stehen im Bericht. Kostet etwas Zeit.")

    uebersetzen_modell: str = Field(UEBERSETZEN_VORGABE, min_length=1, title="Übersetzen",
                                    json_schema_extra=MODELLE,
                                    description="Übersetzt und fasst zu lange Abschnitte knapper. Die Vertonung nennt "
                                                "es bei jeder Anfrage, die Leitstelle wählt nie selbst (Messung "
                                                "19.10.2026: das 80B bleibt der Übersetzer). Was zu groß ist, entlädt "
                                                "die Leitstelle selbst.")

    @field_validator("uebersetzen_modell", mode="before")
    @classmethod
    def _leer_heisst_vorgabe(cls, wert: object) -> object:
        """Ein leerer Wert (früher "Kette der App", gespeichert vor LS-19) gilt als die Vorgabe: ohne Modell lehnt die
        Leitstelle ab."""
        return UEBERSETZEN_VORGABE if isinstance(wert, str) and not wert.strip() else wert

    komfort: float = Field(1.15, ge=1.0, le=1.5, title="Schneller sprechen, unauffällig bis",
                           json_schema_extra={**EINPASSEN, "schritt": 0.05, "einheit": "fach"},
                           description="Bis zu diesem Faktor klingt schnelleres Sprechen noch natürlich. Was darüber läge, wird "
                                       "erst knapper formuliert; hilft das nicht, steht es als Hinweis im Bericht.")
    spaeter_hoechstens: float = Field(0.8, ge=0.0, le=3.0, title="Später beginnen, höchstens",
                                      json_schema_extra={**EINPASSEN, "schritt": 0.1, "einheit": "s"},
                                      description="Ist ein Satz zu lang, darf der nächste so viel später beginnen, bevor "
                                                  "schneller gesprochen wird. Nur wenn der nächste selbst Luft hat.")
    sprecher_schneiden: bool = Field(True, title="An Sprecherwechseln schneiden", json_schema_extra=EINPASSEN,
                                     description="Kommt ein Video ohne Sprecher, erkennt die Vertonung sie vorher selbst. "
                                                 "Jeder antwortet dann zu seiner Zeit. Kostet etwas Rechenzeit.")
    schneiden_dienst: str = Field("klangwerk-hoeren-moss", title="Sprecherwechsel erkennen", json_schema_extra=MODELLE,
                                  description="Sagt der Vertonung, wer wann spricht. MOSS hört auch kurze Antworten heraus "
                                              "(Messung 27.12.2026). Läuft der Dienst nicht, gilt der Dienst für die "
                                              "Sprechertrennung aus dem Bereich Sprecher.")
    hintergrund_behalten: bool = Field(True, title="Musik & Geräusche behalten", json_schema_extra=HINTERGRUND,
                                       description="Nimmt die Stimme aus dem Original und legt die neue über Musik und "
                                                   "Geräusche. Kostet etwas Rechenzeit. Läuft der Dienst nicht, bleibt es bei "
                                                   "der Stimme allein.")
    hintergrund_leiser_db: float = Field(6.0, ge=0.0, le=30.0, title="Beim Sprechen leiser um",
                                         json_schema_extra={**HINTERGRUND, "schritt": 1, "einheit": "dB"},
                                         description="Solange gesprochen wird, treten Musik und Geräusche so weit zurück. "
                                                     "0: so laut wie im Original.")
    dienst_hintergrund: str = Field("klangwerk-stimme-entfernen", title="Stimme entfernen", json_schema_extra=MODELLE,
                                    description="Zerlegt die Aufnahme in Stimme und Rest.")
    hoechstens: float = Field(1.5, ge=1.0, le=2.0, title="Schneller sprechen, höchstens",
                              json_schema_extra={**EINPASSEN, "schritt": 0.05, "einheit": "fach"},
                              description="Schneller wird nie gesprochen; was dann noch fehlt, wird nach hinten geschoben. "
                                          "Gekürzt oder abgeschnitten wird nie.")

    klonen_sprachfremd: Literal["icl", "abdruck"] = Field(
        "abdruck", title="Klonen in fremder Sprache", json_schema_extra={**SPRECHEN, "beschriftungen": {
            "icl": "Mit Referenztext", "abdruck": "Nur Stimmabdruck"}},
        description="Spricht eine Klonstimme eine andere Sprache als ihre Probe (etwa eine englische Stimme deutsch): mit "
                    "Referenztext klingt sie der Probe am ähnlichsten, bringt aber deren Akzent mit; nur der Stimmabdruck "
                    "spricht sauberer, klingt der Probe etwas weniger ähnlich (gemessen 18.10.2026: halb so viele "
                    "Aussprachefehler).")
    sprechtempo: float = Field(11.5, ge=5.0, le=25.0, title="Sprechtempo zu Beginn",
                               json_schema_extra={**EINPASSEN, "schritt": 0.5, "einheit": "Zeichen je s"},
                               description="Damit rechnet die Übersetzung, wie viel Text in die Zeit eines Abschnitts "
                                           "passt, bis eine Stimme genug gesprochen hat; danach gilt ihr gemessenes Tempo.")

    format: Format = Field("mp3", title="Format beim Vorlesen", json_schema_extra={**ERGEBNIS, "beschriftungen": FORMATE},
                           description="Für Vorlesen und Dialoge. Zeitgenau entsteht immer eine WAV in Rate und Kanälen der "
                                       "Quellaufnahme.")
    mp3_bitrate: Literal["96k", "128k", "160k"] = Field("128k", title="Bitrate MP3", json_schema_extra=ERGEBNIS,
                                                        description="Für Sprache in Mono genügen 128 kbit/s.")

    private_stimmen_fuer: list[str] = Field(["rufzeichen", "fundus", "bombel", "zusage", "nachvertoner", "assistent"],
                                            title="Private Stimmen für", json_schema_extra={**STIMMEN, "paar": FREIGABE},
                                            description="Welche Apps (Zugänge der Kellerwolke) private Stimmen nutzen dürfen: "
                                                        "alle oder genau eine. Alle anderen bekommen nur fremde und "
                                                        "Katalogstimmen; der Medienpool nie alle, nur einzeln freigegebene.")

    @field_validator("private_stimmen_fuer")
    @classmethod
    def _medienpool_nur_einzeln(cls, eintraege: list[str]) -> list[str]:
        if any(e.strip().lower() == NUR_EINZELN for e in eintraege):
            raise ValueError("Der Medienpool bekommt nie alle privaten Stimmen, nur einzeln freigegebene")
        return eintraege

    probe_min_s: float = Field(6.0, ge=3.0, le=15.0, title="Probe mindestens", json_schema_extra={**STIMMEN, "einheit": "s"},
                               description="Kürzere Stellen ergeben keine Klonstimme.")

    tubevault_adresse: str = Field("", title="TubeVault", json_schema_extra=VERBINDUNGEN,
                                   description="Zeigt die Vertonungen der Videos hier in der Liste, mit Abhaken, Löschen und neuen "
                                               "Tonspuren. Die Tonspuren selbst bleiben in TubeVault. Leer: nur eigene.")

    zwischenspeicher_gb: int = Field(5, ge=1, le=100, title="Speicher für Abschnitte",
                                     json_schema_extra={**ERGEBNIS, "einheit": "GB"},
                                     description="Gesprochene Abschnitte bleiben, damit Nachbessern nur Geändertes spricht. "
                                                 "Wird es mehr, gehen die am längsten nicht genutzten zuerst.")
