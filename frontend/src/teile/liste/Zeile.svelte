<script lang="ts">
  // Eine Vertonung am Rechner: feste Spalten, jede Taste immer an derselben Stelle
  import { einzelton, groesse, marke, wann } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { kurzWann } from "../../lib/typen";
  import { liste } from "../../lib/vertonungen.svelte";
  import { fertig, inArbeit, spurenText, type Vertonung } from "../../lib/vertonungstypen";
  import Bild from "./Bild.svelte";
  import Loeschtaste from "./Loeschtaste.svelte";
  import Status from "./Status.svelte";
  import { folgeDesLoeschens, spielkennung, standardspur } from "./vorgaenge";

  let { v, offen, onoeffnen, onzusehen }: { v: Vertonung; offen: boolean; onoeffnen: () => void; onzusehen: () => void } = $props();
  const spur = $derived(standardspur(v));
  const spielt = $derived(spur && einzelton.kennung === spielkennung(v, spur));
  const still = (tun: () => unknown) => (e: MouseEvent) => { e.stopPropagation(); void tun(); };
</script>

<div class={["vl-zeile", { offen }]} role="button" tabindex="0" onclick={onoeffnen} onkeydown={(k) => k.key === "Enter" && k.target === k.currentTarget && onoeffnen()}>
  {#if v.zustand === "laeuft"}<span></span>{:else}<input type="checkbox" class="vl-haken" aria-label="{v.name} wählen" checked={liste.gewaehlt.has(v.id)} onclick={(e) => e.stopPropagation()} onchange={() => liste.umschalten(v.id)} />{/if}
  <Bild {v} />
  <span class="vl-titel"><b title={v.name}>{v.name}</b><small>{[v.zusatz, v.dauer_s ? marke(v.dauer_s) : ""].filter(Boolean).join(" · ")}</small></span>
  <span class="vl-leise">{v.spuren.length ? spurenText(v.spuren.length) : ""}</span>
  <span class="vl-zahl">{inArbeit(v) || !v.groesse ? "" : groesse(v.groesse)}</span>
  <span class="vl-datum vl-zahl vl-leise" title={wann(v.datum)}>{v.datum ? kurzWann(v.datum) : ""}</span>
  <Status {v} />
  {#if fertig(v) && spur}
    <button class="wh-taste quadrat still" title={spielt ? "Stopp" : "Anhören"} aria-label={spielt ? "Stopp" : `${v.name} anhören`} onclick={still(() => einzelton.umschalten(spielkennung(v, spur), api.spurAdresse(v, spur)))}><i class="fa-solid {spielt ? 'fa-stop' : 'fa-play'}"></i></button>
    <button class={["wh-taste quadrat still", { "vl-gut": v.zustand === "erledigt" }]} title={v.zustand === "erledigt" ? "Wieder als neu" : "Erledigt"} aria-label={v.zustand === "erledigt" ? "Wieder als neu" : "Erledigt"} onclick={still(() => liste.erledigen([v.id], v.zustand === "neu"))}><i class="fa-solid fa-check"></i></button>
  {:else if v.zustand === "laeuft"}
    <button class="wh-taste quadrat still" title="Zusehen" aria-label="Zusehen" onclick={still(onzusehen)}><i class="fa-solid fa-eye"></i></button><span></span>
  {:else}<span></span><span></span>{/if}
  {#if inArbeit(v)}<button class="wh-taste quadrat still" title="Abbrechen" aria-label="Abbrechen" onclick={still(() => liste.tun(() => api.laufAbbrechen(v.id)))}><i class="fa-solid fa-xmark"></i></button>
  {:else}<Loeschtaste klasse="still" folge={folgeDesLoeschens([v])} tun={() => liste.loeschen([v.id])} />{/if}
</div>
