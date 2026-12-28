<script lang="ts">
  // Fuß der Liste, immer gleich hoch: ohne Auswahl die Summe, mit Auswahl, was sie umfasst und was man damit tut
  import { geraet, groesse } from "appkern-oberflaeche";
  import { liste } from "../../lib/vertonungen.svelte";
  import { inArbeit, spurenText } from "../../lib/vertonungstypen";
  import Loeschtaste from "./Loeschtaste.svelte";
  import { folgeDesLoeschens } from "./vorgaenge";

  const g = $derived(liste.auswahl);
  const spuren = $derived(g.reduce((n, v) => n + (inArbeit(v) ? 0 : v.spuren.length), 0));
  const bytes = $derived(g.reduce((n, v) => n + (inArbeit(v) ? 0 : v.groesse), 0));
  const neue = $derived(g.filter((v) => v.zustand === "neu").map((v) => v.id));
  const summe = $derived(liste.summe(liste.zustand));
  async function erledigen() { if (await liste.erledigen(neue)) liste.auswahlAufheben(); }
  async function loeschen() { if (await liste.loeschen(g.map((v) => v.id))) liste.auswahlAufheben(); }
</script>

<div class={["vl-fuss", { "wh-telefon": geraet.mobil }]}>
  {#if g.length || liste.waehlt}
    <b class="wh-zahl">{g.length} gewählt</b>
    {#if g.length}<span class="vl-leise vl-eine">{[geraet.mobil ? "" : spuren ? spurenText(spuren).replace("Spur", "Tonspur") : "keine Tonspur", bytes ? groesse(bytes) : "", geraet.mobil || !g.some((v) => v.art === "video") ? "" : "Videos bleiben"].filter(Boolean).join(" · ")}</span>{/if}
    <span class="wh-luft"></span>
    <button class={["wh-taste", { quadrat: geraet.mobil }]} disabled={!neue.length} title="Erledigt" aria-label="Erledigt" onclick={erledigen}><i class="fa-solid fa-check"></i>{#if !geraet.mobil}Erledigt{/if}</button>
    {#if g.length}<Loeschtaste text={geraet.mobil ? "" : "Löschen"} folge={folgeDesLoeschens(g)} tun={loeschen} />{/if}
    <button class="wh-taste quadrat still" title="Auswahl aufheben" aria-label="Auswahl aufheben" onclick={() => liste.auswahlAufheben()}><i class="fa-solid fa-xmark"></i></button>
  {:else}
    <span class="vl-leise wh-zahl">{summe.anzahl} {summe.anzahl === 1 ? "Eintrag" : "Einträge"}{summe.groesse ? ` · ${groesse(summe.groesse)}` : ""}</span>
    <span class="wh-luft"></span>
    <span class="vl-leise"><i class="fa-solid fa-trash"></i> 1 Sekunde halten</span>
  {/if}
</div>
