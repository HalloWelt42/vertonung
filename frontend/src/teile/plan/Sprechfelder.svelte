<script lang="ts">
  // Sprechtempo und Format des Ergebnisses; zeitgenau bestimmt beides die Aufnahme
  import { FORMATE, SPRECHTEMPI } from "../../lib/auswahlen";
  import type { Planwerk } from "../../lib/plan.svelte";
  import type { Format } from "../../lib/typen";
  import Feld from "../Feld.svelte";

  let { werk, zweizeilig = false }: { werk: Planwerk; zweizeilig?: boolean } = $props();
  const tempo = $derived(werk.plan?.rollen[0]?.tempo ?? 1);
  const tempi = $derived(SPRECHTEMPI.some((t) => t.wert === tempo) ? SPRECHTEMPI : [...SPRECHTEMPI, { wert: tempo, titel: `${Math.round(tempo * 100)} %` }]);
</script>

{#if werk.plan && werk.art !== "zeitgenau"}
  <Feld name="Sprechtempo" wert={tempo} optionen={tempi} farbe={3} {zweizeilig} onwahl={(t) => werk.tempoSetzen(t)} />
  <Feld name="Format" wert={werk.plan.ziel.format as Format} optionen={FORMATE} farbe={4} {zweizeilig} onwahl={(f) => werk.formatSetzen(f)} />
{/if}
