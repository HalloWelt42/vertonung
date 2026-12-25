<script lang="ts">
  // Die eine Haupttaste des Plans; ist alles gesprochen, fehlt sie
  import type { Planwerk } from "../../lib/plan.svelte";

  let { werk, kurz = false }: { werk: Planwerk; kurz?: boolean } = $props();
  const t = $derived(werk.sprechtaste);
</script>

{#if t}
  <button class="wh-taste haupt" title={t.text} aria-label={t.text} disabled={t.laeuft} onclick={() => werk.sprechen()}>
    <i class="fa-solid {t.laeuft ? 'fa-circle-notch fa-spin' : 'fa-microphone'}"></i>{#if kurz}{#if t.kurz}<span>{t.kurz}</span>{/if}{:else}<span>{t.text}</span>{/if}</button>
{/if}
