<script lang="ts">
  // Alle Sätze, nur die geänderten, nur die mit älterer Sprachausgabe oder nur die mit Hinweis; leere Möglichkeiten erscheinen nicht
  import { AELTER, type Planwerk, type Satzfilter } from "../../lib/plan.svelte";

  let { werk }: { werk: Planwerk } = $props();
  const wahl = $derived<[Satzfilter, string][]>([
    ["alle", `Alle ${werk.plan?.abschnitte.length ?? 0}`],
    ...(werk.ergebnis && (werk.geaendert || werk.filter === "geaendert") ? [["geaendert", `${werk.geaendert} geändert`] as [Satzfilter, string]] : []),
    ...(werk.veraltet || werk.filter === "veraltet" ? [["veraltet", `${werk.veraltet} älter`] as [Satzfilter, string]] : []),
    ...(werk.hinweise || werk.filter === "hinweis" ? [["hinweis", werk.hinweise === 1 ? "1 Hinweis" : `${werk.hinweise} Hinweise`] as [Satzfilter, string]] : [])]);
</script>

{#if wahl.length > 1}
  <span class="wh-wahl">{#each wahl as [f, text] (f)}<button class={{ an: werk.filter === f }} title={f === "veraltet" ? AELTER : undefined} aria-pressed={werk.filter === f} onclick={() => (werk.filter = f)}>{text}</button>{/each}</span>
{/if}
