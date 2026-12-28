<script lang="ts">
  // Die Bereiche der Vertonung in der gemeinsamen Schale (Kopf, Aufträge, Protokoll, Einstellungen, Hilfe).
  // Aus der Kellerwolke geöffnet: "Vorlesen" an einem Text, "Neu sprechen" an einer Aufnahme mit Transkript (beides
  // erst anlegen, dann sprechen), "In Vertonung öffnen" führt zum Plan neben der Datei, "Transkript öffnen" zum Text.
  import { ereignisseBenennen, hilfeThemen, Schale, type Anfrage, type Bereich } from "appkern-oberflaeche";
  import * as api from "./lib/api";
  import * as tapi from "./transkription/lib/api";
  import * as wege from "./transkription/lib/wege";
  import Einstellungen from "./seiten/Einstellungen.svelte";
  import Notizen from "./seiten/Notizen.svelte";
  import Stimmen from "./seiten/Stimmen.svelte";
  import Vertonen from "./seiten/Vertonen.svelte";

  hilfeThemen(import.meta.glob<string>("./hilfe/*.md", { query: "?raw", import: "default", eager: true }), ["ueberblick", "vertonen", "stimmen", "notizen", "koppeln"]);
  ereignisseBenennen({
    "aufnahme.hochgeladen": "Aufnahme hochgeladen",
    "transkript.geloescht": "Transkript in den Papierkorb",
    "aufnahme.geloescht": "Aufnahme in den Papierkorb",
    "sprecher.ohne_trennung": "Sprecher ohne Sprechertrennung",
  });

  const bereiche: Bereich[] = [
    { schluessel: "vertonen", titel: "Vertonungen", symbol: "fa-wave-square", seite: Vertonen, reiter: true },
    { schluessel: "stimmen", titel: "Stimmen", symbol: "fa-user-group", seite: Stimmen, reiter: true },
    { schluessel: "notizen", titel: "Notizen", symbol: "fa-microphone", seite: Notizen, reiter: true },
    { schluessel: "einstellungen", titel: "Einstellungen", symbol: "fa-sliders", seite: Einstellungen, reiter: true },
  ];

  async function oeffnen(a: Anfrage): Promise<string> {
    if (a.aktion === "vorlesen") return `vertonen/neu/vorlesen/anfrage/${a.id}`;
    if (a.aktion === "neu_sprechen") return `vertonen/neu/zeitgenau/anfrage/${a.id}`;
    const plan = a.aktion === "transkript_oeffnen" ? null : await api.planZurDatei(a.knoten_id, a.id);
    if (plan) return `vertonen/${plan}/anfrage/${a.id}`;
    // Ton und Video: der Text, wenn es einen gibt, sonst die Aufnahme zum Anhören und Transkribieren
    const aufnahme = await tapi.aufnahme(a.knoten_id, a.id).catch(() => null);
    if (!aufnahme) return `vertonen/neu/vorlesen/anfrage/${a.id}`;
    const text = aufnahme.transkripte[0];
    return text ? wege.transkript(text.id, a.id) : wege.aufnahme(a.knoten_id, a.id);
  }
</script>

<Schale {bereiche} fassung={__APP_FASSUNG__} {oeffnen} form="kopf" kopfNavigation="flach" praegung="schlicht" schriftzug="Vertonung" marke="/symbol-frei.svg"
        ansicht={{ schrift: "mittel" }} telefonQuer={["vertonen", "vertonen/*", "stimmen", "stimmen/*", "notizen", "notizen/*", "einstellungen", "einstellungen/*"]} telefonDicht hilfe />
