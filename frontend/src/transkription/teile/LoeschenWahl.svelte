<script lang="ts">
  // Was in den Papierkorb soll (HELF-154): alles, nur der Text oder nur die Aufnahme. Angeboten wird nur, was es gibt;
  // jede Taste löst nach einer Sekunde Halten aus.
  import { HaltenTaste } from "appkern-oberflaeche";
  import type { LoeschenWas } from "../lib/typen";

  let { transkript, aufnahme, beschaeftigt = false, nebeneinander = false, onabbrechen, onja }: {
    transkript: boolean; aufnahme: boolean; beschaeftigt?: boolean; nebeneinander?: boolean;
    onabbrechen: () => void; onja: (was: LoeschenWas) => unknown;
  } = $props();

  const wahlen = $derived([
    ...(transkript && aufnahme ? [{ was: "ganz" as const, titel: "Notiz ganz", folge: "Aufnahme und Text", symbol: "fa-trash-can" }] : []),
    ...(transkript ? [{ was: "transkript" as const, titel: aufnahme ? "Nur Text" : "Text", folge: aufnahme ? "Die Aufnahme bleibt" : "", symbol: "fa-file-lines" }] : []),
    ...(aufnahme ? [{ was: "aufnahme" as const, titel: transkript ? "Nur Aufnahme" : "Aufnahme", folge: transkript ? "Der Text bleibt" : "", symbol: "fa-microphone" }] : []),
  ]);
</script>

<div class="tn-loeschen">
  <div class={["tn-halteliste", { nebeneinander }]}>
    {#each wahlen as w (w.was)}
      <HaltenTaste klasse="wh-taste tn-halten" titel="{w.titel} in den Papierkorb: 1 Sekunde halten" gesperrt={beschaeftigt} onausgeloest={() => onja(w.was)}><i class="fa-solid {w.symbol}"></i><span><b>{w.titel}</b><small>{w.folge}</small></span></HaltenTaste>
    {/each}
    <button class="wh-taste" onclick={onabbrechen} disabled={beschaeftigt}>Abbrechen</button>
  </div>
  <p class="tn-hinweis">1 Sekunde halten. In der Kellerwolke lässt es sich zurückholen.</p>
</div>
