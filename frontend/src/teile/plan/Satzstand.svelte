<script lang="ts">
  // Stand eines Satzes in kurzen Wörtern: geändert, ältere Sprachausgabe, offen, wird übersetzt, dazu was beim Sprechen auffiel
  import { AELTER, hinweiseVon, type Planwerk } from "../../lib/plan.svelte";
  import type { Abschnitt } from "../../lib/typen";

  let { werk, a }: { werk: Planwerk; a: Abschnitt } = $props();
  const stand = $derived(werk.stand(a));
</script>

{#if werk.wirdUebersetzt(a)}<span class="vt-stand">wird übersetzt</span>
{:else if stand === "geaendert"}<span class="vt-stand ernst">geändert</span>
{:else if stand === "veraltet"}<span class="vt-stand" title={AELTER}>ältere Sprachausgabe</span>
{:else if stand === "offen" && werk.ergebnis}<span class="vt-stand ernst">offen</span>{/if}
{#each hinweiseVon(a) as h (h.text)}<span class={["vt-stand", { ernst: h.ernst }]} title={h.titel}>{h.text}</span>{/each}
