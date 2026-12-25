<script lang="ts">
  // Tasten des Plans am Telefon: hochkant im Kopf der App, quer rechts neben dem Text
  import type { Snippet } from "svelte";
  import { zurueck } from "appkern-oberflaeche";
  import type { Planwerk } from "../../lib/plan.svelte";
  import Sprechtaste from "./Sprechtaste.svelte";

  export type Plantafel = "stimmen" | "mehr" | null;
  let { werk, quer = false, tafel = $bindable(), marken }: {
    werk: Planwerk; quer?: boolean; tafel: Plantafel; marken?: Snippet } = $props();
  const umschalten = (t: Plantafel) => (tafel = tafel === t ? null : t);
</script>

<div class={quer ? "wh-querleiste" : "wh-kopfzeile"}>
  <button class="wh-taste quadrat still" title="Zurück" aria-label="Zurück" onclick={() => zurueck("vertonen")}><i class="fa-solid fa-chevron-left"></i></button>
  {#if !quer}<b>{werk.plan?.name ?? ""}</b>{@render marken?.()}{/if}
  {#if werk.plan}
    <button class={["wh-taste quadrat", { an: tafel === "stimmen" }]} data-tafeltaste title="Stimmen" aria-label="Stimmen" aria-expanded={tafel === "stimmen"} onclick={() => umschalten("stimmen")}><span class="wh-vierfarben"><s></s><s></s><s></s><s></s></span></button>
    {#if quer && werk.plan.ausgangssprache}<button class={["wh-taste quadrat", { an: werk.mitOriginal }]} title="Original" aria-label="Original" aria-pressed={werk.mitOriginal} onclick={() => (werk.mitOriginal = !werk.mitOriginal)}><i class="fa-solid fa-language"></i></button>{/if}
    <Sprechtaste {werk} kurz />
    <button class={["wh-taste quadrat", { an: tafel === "mehr" }]} data-tafeltaste title="Mehr" aria-label="Mehr" aria-expanded={tafel === "mehr"} onclick={() => umschalten("mehr")}><i class="fa-solid fa-ellipsis-vertical"></i></button>
  {/if}
</div>
