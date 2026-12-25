<script lang="ts">
  // Die Bereiche der Vertonung in der gemeinsamen Schale (Kopf, Aufträge, Protokoll, Einstellungen, Hilfe).
  // Aus der Kellerwolke geöffnet: "Vorlesen" an einem Text, "Neu sprechen" an einer Aufnahme mit Transkript (beides
  // erst anlegen, dann sprechen), "In Vertonung öffnen" führt zum Plan neben der Datei.
  import { hilfeThemen, Schale, type Anfrage, type Bereich } from "appkern-oberflaeche";
  import * as api from "./lib/api";
  import Stimmen from "./seiten/Stimmen.svelte";
  import Vertonen from "./seiten/Vertonen.svelte";

  hilfeThemen(import.meta.glob<string>("./hilfe/*.md", { query: "?raw", import: "default", eager: true }), ["ueberblick", "vertonen", "stimmen", "koppeln"]);

  const bereiche: Bereich[] = [
    { schluessel: "vertonen", titel: "Vertonen", symbol: "fa-wave-square", seite: Vertonen, reiter: true },
    { schluessel: "stimmen", titel: "Stimmen", symbol: "fa-user-group", seite: Stimmen, reiter: true },
  ];

  async function oeffnen(a: Anfrage): Promise<string> {
    if (a.aktion === "vorlesen") return `vertonen/neu/vorlesen/anfrage/${a.id}`;
    if (a.aktion === "neu_sprechen") return `vertonen/neu/zeitgenau/anfrage/${a.id}`;
    const plan = await api.planZurDatei(a.knoten_id, a.id);
    return plan ? `vertonen/${plan}/anfrage/${a.id}` : `vertonen/neu/vorlesen/anfrage/${a.id}`;
  }
</script>

<Schale {bereiche} fassung={__APP_FASSUNG__} {oeffnen} form="kopf" kopfNavigation="flach" praegung="schlicht" schriftzug="Vertonung" marke="/symbol-frei.svg"
        ansicht={{ schrift: "mittel" }} telefonQuer={["vertonen", "vertonen/*", "stimmen", "stimmen/*"]} telefonDicht hilfe />
