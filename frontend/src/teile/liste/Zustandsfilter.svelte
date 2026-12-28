<script lang="ts">
  // Filter nach Zustand mit Anzahl; am Telefon als Reihe aus Zeichen über den Reitern
  import { liste } from "../../lib/vertonungen.svelte";
  import { ZUSTAENDE } from "../../lib/vertonungstypen";

  let { telefon = false }: { telefon?: boolean } = $props();
  const faecher = [{ wert: null, titel: "Alle", symbol: "fa-layer-group" }, ...ZUSTAENDE];
</script>

<div class={telefon ? "vl-tfilter" : "wh-wahl"} role="group" aria-label="Zustand">
  {#each faecher as f (f.titel)}
    <button class={{ an: liste.zustand === f.wert }} title={f.titel} aria-label="{f.titel}, {liste.summe(f.wert).anzahl}" aria-pressed={liste.zustand === f.wert} onclick={() => liste.filtern(f.wert)}>{#if telefon}<i class="fa-solid {f.symbol}"></i>{:else}{f.titel}{/if}<span class="wh-zahl">{liste.summe(f.wert).anzahl}</span></button>
  {/each}
</div>
