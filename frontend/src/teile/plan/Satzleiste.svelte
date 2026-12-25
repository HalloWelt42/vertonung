<script lang="ts">
  // Telefon: Tasten des angetippten Satzes, an der Stelle des Spielers
  import type { Planwerk } from "../../lib/plan.svelte";

  let { werk, onabhier }: { werk: Planwerk; onabhier: (zeit: number) => void } = $props();
  const a = $derived(werk.plan?.abschnitte.find((x) => x.nr === werk.gewaehlt) ?? null);
  const stelle = $derived(werk.lage.find((l) => l.nr === werk.gewaehlt) ?? null);
</script>

{#if a}
  <div class="vt-satzleiste wh-telefon">
    {#if werk.bearbeitet === a.nr}
      <span class="vt-satzname">Satz {a.nr} ändern</span>
      <!-- Tippen nimmt dem Feld sonst den Fokus und speicherte, bevor Abbrechen greift -->
      <button class="wh-taste still" onpointerdown={(e) => e.preventDefault()} onclick={() => (werk.bearbeitet = null)}>Abbrechen</button>
      <button class="wh-taste an" onclick={() => (document.activeElement as HTMLElement | null)?.blur()}>Fertig</button>
    {:else}
      {#if werk.stand(a) !== "offen"}
        <button class="wh-taste quadrat an" title={werk.einzeln === a.nr ? "Stopp" : "Satz anhören"} aria-label={werk.einzeln === a.nr ? "Stopp" : "Satz anhören"} onclick={() => werk.satzAnhoeren(a)}><i class="fa-solid {werk.einzeln === a.nr ? 'fa-stop' : 'fa-play'}"></i></button>
      {/if}
      <span class="vt-satzname">Satz {a.nr}<small>{[werk.dauer(a), werk.art === "zeitgenau" ? werk.zeitfenster(a) : ""].filter(Boolean).join(" · ")}</small></span>
      {#if stelle}<button class="wh-taste quadrat still" title="Ab hier abspielen" aria-label="Ab hier abspielen" onclick={() => { onabhier(stelle.von); werk.gewaehlt = null; }}><i class="fa-solid fa-forward"></i></button>{/if}
      {#if !werk.wirdUebersetzt(a)}<button class="wh-taste quadrat still" title="Ändern" aria-label="Ändern" onclick={() => (werk.bearbeitet = a.nr)}><i class="fa-solid fa-pen"></i></button>{/if}
      <button class="wh-taste quadrat still" title="Schließen" aria-label="Schließen" onclick={() => (werk.gewaehlt = null)}><i class="fa-solid fa-xmark"></i></button>
    {/if}
  </div>
{/if}
