<script lang="ts">
  // Eine Vertonung am Telefon: Bild, Titel, eine Zeile Angaben und genau eine Taste, die zu ihrem Zustand passt
  import { einzelton, groesse } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { kurzWann } from "../../lib/typen";
  import { liste } from "../../lib/vertonungen.svelte";
  import { spurenText, type Vertonung } from "../../lib/vertonungstypen";
  import Bild from "./Bild.svelte";
  import Loeschtaste from "./Loeschtaste.svelte";
  import Status from "./Status.svelte";
  import { folgeDesLoeschens, spielkennung, standardspur } from "./vorgaenge";

  let { v, onoeffnen, onzusehen }: { v: Vertonung; onoeffnen: () => void; onzusehen: () => void } = $props();
  const spur = $derived(standardspur(v));
  const spielt = $derived(spur && einzelton.kennung === spielkennung(v, spur));
  const gewaehlt = $derived(liste.gewaehlt.has(v.id));
  const still = (tun: () => unknown) => (e: MouseEvent) => { e.stopPropagation(); void tun(); };
  const tippen = () => { if (!liste.waehlt) onoeffnen(); else if (v.zustand !== "laeuft") liste.umschalten(v.id); };
</script>

<div class={["vl-tzeile", { offen: gewaehlt }]} role="button" tabindex="0" onclick={tippen} onkeydown={(k) => k.key === "Enter" && k.target === k.currentTarget && tippen()}>
  <Bild {v} />
  <span class="vl-titel"><b>{v.name}</b>
    <small>{#if v.zustand === "laeuft" || v.zustand === "wartet"}<Status {v} knapp />{:else}{[v.groesse ? groesse(v.groesse) : v.grund, v.spuren.length > 1 ? spurenText(v.spuren.length) : "", v.datum ? kurzWann(v.datum) : ""].filter(Boolean).join(" · ")}{/if}</small></span>
  {#if liste.waehlt}
    {#if v.zustand !== "laeuft"}<span class={["vl-haken", { an: gewaehlt }]} aria-hidden="true"></span>{:else}<span></span>{/if}
  {:else if v.zustand === "neu"}<button class="wh-taste quadrat still" title="Erledigt" aria-label="Erledigt" onclick={still(() => liste.erledigen([v.id]))}><i class="fa-solid fa-check"></i></button>
  {:else if v.zustand === "reste"}<Loeschtaste klasse="still" folge={folgeDesLoeschens([v])} tun={() => liste.loeschen([v.id])} />
  {:else if v.zustand === "laeuft"}<button class="wh-taste quadrat still" title="Zusehen" aria-label="Zusehen" onclick={still(onzusehen)}><i class="fa-solid fa-eye"></i></button>
  {:else if v.zustand === "wartet"}<button class="wh-taste quadrat still" title="Abbrechen" aria-label="Abbrechen" onclick={still(() => liste.tun(() => api.laufAbbrechen(v.id)))}><i class="fa-solid fa-xmark"></i></button>
  {:else if spur}<button class="wh-taste quadrat still" title={spielt ? "Stopp" : "Anhören"} aria-label={spielt ? "Stopp" : "Anhören"} onclick={still(() => einzelton.umschalten(spielkennung(v, spur), api.spurAdresse(v, spur)))}><i class="fa-solid {spielt ? 'fa-stop' : 'fa-play'}"></i></button>
  {:else}<span></span>{/if}
</div>
