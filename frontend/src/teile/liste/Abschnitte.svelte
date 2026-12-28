<script lang="ts">
  // Die Zeilen, nach Zustand in Abschnitte geteilt; deren Köpfe haften und tragen die Taste für den ganzen Abschnitt
  import type { Snippet } from "svelte";
  import { groesse, Nachladen } from "appkern-oberflaeche";
  import { liste } from "../../lib/vertonungen.svelte";
  import { ZUSTAENDE, type Vertonung } from "../../lib/vertonungstypen";
  import Loeschtaste from "./Loeschtaste.svelte";

  let { zeile }: { zeile: Snippet<[Vertonung]> } = $props();
  const abschnitte = $derived(ZUSTAENDE.map((z) => ({ ...z, zeilen: liste.eintraege.filter((e) => e.zustand === z.wert), summe: liste.summe(z.wert) })).filter((a) => a.zeilen.length));
</script>

{#each abschnitte as a (a.wert)}
  <div class="vl-abschnitt"><b>{a.titel}</b><span class="vl-leise wh-zahl">{a.summe.anzahl}{a.summe.groesse && a.wert !== "laeuft" && a.wert !== "wartet" ? ` · ${groesse(a.summe.groesse)}` : ""}</span><span class="wh-luft"></span>
    {#if a.wert === "neu"}<button class="wh-taste still" onclick={() => liste.alleErledigen()}><i class="fa-solid fa-check-double"></i>Alle erledigt</button>
    {:else if a.wert === "reste"}<Loeschtaste klasse="still" text="Alle löschen" folge="{a.summe.anzahl} Reste löschen" tun={() => liste.resteLoeschen()} />{/if}</div>
  {#each a.zeilen as v (v.id)}{@render zeile(v)}{/each}
{:else}
  <p class="vt-leer">{liste.gesamt === null ? (liste.fehler ? "" : "Lädt ...") : liste.suche || liste.zustand ? "Nichts gefunden." : "Noch keine Vertonung."}</p>
{/each}
{#if liste.gesamt !== null && liste.eintraege.length < liste.gesamt}
  <Nachladen geladen={liste.eintraege.length} gesamt={liste.gesamt} laedt={liste.laedt} fehler={liste.fehler} onmehr={() => void liste.mehr()} />
{/if}
