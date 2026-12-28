<script lang="ts">
  // Original und Tonspuren im Wechsel hören: alle stehen immer an derselben Stelle, hörbar ist eine
  import { marke } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { dort, type Vertonung } from "../../lib/vertonungstypen";

  let { v }: { v: Vertonung } = $props();
  const quellen = $derived([{ id: "original", titel: "Original", adresse: api.filmAdresse(dort(v)) }, ...v.spuren.map((s) => ({ id: s.id, titel: s.stimme, adresse: api.spurAdresse(v, s) }))]);
  let gewaehlt = $state("original");
  let laeuft = $state(false);
  let zeit = $state(0);
  let ton = $state<HTMLAudioElement>();
  const quelle = $derived(quellen.find((q) => q.id === gewaehlt) ?? quellen[0]);
  let weiter = 0;                 // Stelle, an der die neue Quelle einsetzt

  function wechseln(id: string) {
    weiter = ton?.currentTime ?? 0;
    const spielt = laeuft;
    gewaehlt = id;
    ton?.addEventListener("loadedmetadata", () => { if (!ton) return; ton.currentTime = weiter; if (spielt) void ton.play(); }, { once: true });
  }
  const springen = (e: Event) => { if (ton) ton.currentTime = Number((e.currentTarget as HTMLInputElement).value); };
  $effect(() => () => ton?.pause());
</script>

<div class="vl-vergleich">
  <audio bind:this={ton} src={quelle.adresse} preload="metadata" ontimeupdate={() => (zeit = ton?.currentTime ?? 0)} onplay={() => (laeuft = true)} onpause={() => (laeuft = false)}></audio>
  <button class="wh-taste quadrat" title={laeuft ? "Pause" : "Abspielen"} aria-label={laeuft ? "Pause" : "Abspielen"} onclick={() => (laeuft ? ton?.pause() : void ton?.play())}><i class="fa-solid {laeuft ? 'fa-pause' : 'fa-play'}"></i></button>
  <input type="range" min="0" max={v.dauer_s ?? 0} step="1" value={zeit} aria-label="Stelle" oninput={springen} /><span class="vl-zahl">{marke(zeit)}</span>
  <div class="vl-quellen" role="group" aria-label="Zu hören">{#each quellen as q (q.id)}<button class={["wh-taste", { an: q.id === gewaehlt }]} aria-pressed={q.id === gewaehlt} onclick={() => wechseln(q.id)}>{q.titel}</button>{/each}</div>
</div>
