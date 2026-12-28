<script lang="ts">
  // Ein Video noch einmal vertonen: es bekommt eine weitere Tonspur, die vorhandenen bleiben
  import { onMount } from "svelte";
  import { Auswahl } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { liste } from "../../lib/vertonungen.svelte";
  import type { Untertitelwahl, Vertonung } from "../../lib/vertonungstypen";

  let { v, ongeaendert }: { v: Vertonung; ongeaendert: () => void } = $props();
  const UNTERTITEL: { wert: Untertitelwahl; titel: string }[] = [{ wert: "any", titel: "auch automatische" }, { wert: "manual", titel: "nur vom Autor" }, { wert: "never", titel: "nie, selbst transkribieren" }];
  let stimmen = $state<string[]>([]);
  let stimme = $state("");
  let untertitel = $state<Untertitelwahl>("any");
  let hintergrund = $state(true);
  let sendet = $state(false);

  onMount(() => {
    void api.vertonwahl(v.id).then((w) => { stimmen = w.stimmen; stimme = w.stimme ?? w.stimmen[0] ?? ""; untertitel = w.untertitel; }).catch(() => {});
    void api.einstellungWert<boolean>("hintergrund_behalten").then((w) => { if (w != null) hintergrund = w; }).catch(() => {});
  });
  async function vertonen() {
    sendet = true;
    await liste.tun(() => api.neuVertonen(v.id, { stimme: stimme || null, untertitel, hintergrund }));
    sendet = false;
    ongeaendert();
  }
</script>

<h3>Neu vertonen</h3>
<div class="vl-form">
  <span>Stimme</span><div class="wh-feld"><Auswahl titel="Stimme" wert={stimme} optionen={stimmen.map((s) => ({ wert: s, titel: s }))} platzhalter="Keine Stimme" onwahl={(s) => (stimme = s)} /></div>
  <span>Untertitel</span><div class="wh-feld"><Auswahl titel="Untertitel" wert={untertitel} optionen={UNTERTITEL} onwahl={(u) => (untertitel = u)} /></div>
  <span></span><label class="vl-ja"><input type="checkbox" class="vl-haken" bind:checked={hintergrund} />Musik & Geräusche behalten</label>
  <span></span><button class="wh-taste haupt" disabled={sendet || !stimme} onclick={vertonen}><i class="fa-solid fa-wave-square"></i>Vertonen</button>
</div>
