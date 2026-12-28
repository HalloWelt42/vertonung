<script lang="ts">
  // Die Tonspuren einer Vertonung: welche gilt, woher sie kommt, anhören, einzeln löschen
  import { einzelton, geraet, groesse, wann } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { kurzWann } from "../../lib/typen";
  import { liste } from "../../lib/vertonungen.svelte";
  import type { Tonspur, Vertonung } from "../../lib/vertonungstypen";
  import Loeschtaste from "./Loeschtaste.svelte";
  import { spielkennung } from "./vorgaenge";

  let { v, ongeaendert }: { v: Vertonung; ongeaendert: () => void } = $props();
  const mehrere = $derived(v.spuren.length > 1);
  const angaben = (s: Tonspur) => [s.hintergrund == null ? "" : s.hintergrund ? "mit Hintergrund" : "nur Stimme", s.datum ? kurzWann(s.datum) : "",
    s.version ? `Version ${s.version}` : "", geraet.mobil && s.groesse ? groesse(s.groesse) : ""].filter(Boolean).join(" · ");
  async function tun(arbeit: () => Promise<unknown>) { await liste.tun(arbeit); ongeaendert(); }
</script>

{#each v.spuren as s (s.id)}
  {@const spielt = einzelton.kennung === spielkennung(v, s)}
  <div class={["vl-spur", { mehrere }]}>
    {#if mehrere}<input type="radio" class="vl-punkt" name="standard-{v.id}" checked={s.standard} title="Diese Spur abspielen" aria-label="{s.stimme}: diese Spur abspielen" onchange={() => tun(() => api.spurAlsStandard(v.id, s.id))} />{/if}
    <span class="vl-titel"><b title={s.stimme}>{s.stimme}{#if mehrere && s.standard}<em>Standard</em>{/if}</b><small title={wann(s.datum)}>{angaben(s)}</small></span>
    {#if !geraet.mobil}<span class="vl-zahl">{s.groesse ? groesse(s.groesse) : ""}</span>{/if}
    <button class="wh-taste quadrat still" title={spielt ? "Stopp" : "Anhören"} aria-label={spielt ? "Stopp" : `${s.stimme} anhören`} onclick={() => einzelton.umschalten(spielkennung(v, s), api.spurAdresse(v, s))}><i class="fa-solid {spielt ? 'fa-stop' : 'fa-play'}"></i></button>
    <Loeschtaste klasse="still" folge="Tonspur löschen{s.groesse ? ` (${groesse(s.groesse)})` : ''}{v.art === 'video' ? ', das Video bleibt' : ''}\n{v.pfad}" tun={() => tun(() => api.spurLoeschen(v.id, s.id))} />
  </div>
{/each}
