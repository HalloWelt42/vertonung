<script lang="ts">
  // Das Ergebnis mitnehmen: herunterladen oder in der Kellerwolke zeigen
  import { inKellerwolke } from "appkern-oberflaeche";
  import type { Planwerk } from "../../lib/plan.svelte";

  let { werk, beschriftet = false }: { werk: Planwerk; beschriftet?: boolean } = $props();
  const wolke = $derived(werk.ergebnis ? inKellerwolke(werk.ergebnis.pfad) : null);
</script>

{#if werk.ergebnis}
  <a class={["wh-taste", { quadrat: !beschriftet }]} href={werk.ergebnisAdresse()} download={werk.ergebnis.pfad.split("/").at(-1)} title="Speichern" aria-label="Speichern"><i class="fa-solid fa-download"></i>{#if beschriftet}Speichern{/if}</a>
  {#if wolke}<a class={["wh-taste", { quadrat: !beschriftet }]} href={wolke} title="In der Kellerwolke zeigen" aria-label="In der Kellerwolke zeigen"><i class="fa-solid fa-cloud"></i>{#if beschriftet}Kellerwolke{/if}</a>{/if}
{/if}
