<script lang="ts">
  // Zeitgenau: zwei Minuten Original und neue Sprache übereinander, um den Satz, der gerade dran ist
  import { marke } from "appkern-oberflaeche";
  import { geschoben, gestaucht, type Planwerk } from "../../lib/plan.svelte";

  let { werk }: { werk: Planwerk } = $props();
  const FENSTER_S = 120;
  const VORLAUF_S = 10;
  const mitte = $derived(werk.plan?.abschnitte.find((a) => a.nr === (werk.gewaehlt ?? werk.jetzt)) ?? werk.saetze[0]);
  const ab = $derived(Math.max(0, Math.floor(((mitte?.start ?? 0) - VORLAUF_S) / VORLAUF_S) * VORLAUF_S));
  const imFenster = $derived((werk.plan?.abschnitte ?? []).filter((a) => (a.start ?? 0) < ab + FENSTER_S && (a.ende ?? 0) > ab));
  const ort = (von: number, laenge: number) => `left:${Math.max(0, ((von - ab) / FENSTER_S) * 100)}%; width:${Math.max(0.4, (laenge / FENSTER_S) * 100)}%`;
</script>

<div class="vt-spuren">
  <span>Original</span>
  <div class="vt-spur">{#each imFenster as a (a.nr)}<i style={ort(a.start ?? 0, (a.ende ?? 0) - (a.start ?? 0))}></i>{/each}</div>
  <span>Neu</span>
  <div class="vt-spur">{#each imFenster.filter((a) => a.dauer_s != null) as a (a.nr)}
    <i class={geschoben(a) ? "geschoben" : gestaucht(a) ? "gestaucht" : "passt"} style={ort((a.start ?? 0) + (a.bericht?.versatz_s ?? 0), werk.laenge(a))}></i>{/each}</div>
  <p class="vt-legende"><span>{marke(ab)} bis {marke(ab + FENSTER_S)}</span><span><i class="passt"></i>passt</span><span><i class="gestaucht"></i>schneller</span><span><i class="geschoben"></i>später</span></p>
</div>
