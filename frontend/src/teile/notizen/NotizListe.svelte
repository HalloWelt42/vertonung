<script lang="ts">
  // Die Notizen als Liste: laufende Aufnahme und noch nicht hochgeladene zuoberst, dann die neuesten; weitere beim Rollen.
  import { onMount } from "svelte";
  import { aufnahme, einzelton, geraet, HaltenTaste, marke, Nachladen, wann, type Gespeichert } from "appkern-oberflaeche";
  import { belegtFuer } from "../../lib/mikrofon.svelte";
  import { notizen } from "../../lib/notizen.svelte";
  import type { Laufend, Notiz } from "../../lib/notiztypen";
  import { kurzWann } from "../../lib/typen";
  import * as tapi from "../../transkription/lib/api";
  import { fortsetzung } from "../../transkription/lib/fortsetzung.svelte";

  let { gewaehlt, auswahl = null, liegend, sendet, onoeffnen, onaufnahme, onsenden, onverwerfen }: {
    gewaehlt: string | null; auswahl?: string[] | null; liegend: Gespeichert[]; sendet: string | null;
    onoeffnen: (n: Notiz) => void; onaufnahme: () => void; onsenden: (g: Gespeichert) => void; onverwerfen: (g: Gespeichert) => void } = $props();

  let blatt = $state<HTMLElement>();
  const nimmtAuf = $derived(belegtFuer("notiz"));
  const spielt = $derived(einzelton.kennung?.startsWith("notiz:") ? einzelton.kennung.slice(6) : null);

  onMount(() => {
    void notizen.laden().then(() => blatt?.scrollTo({ top: notizen.rollstelle }));
    blatt?.scrollTo({ top: notizen.rollstelle });
  });

  const anhoeren = (n: Notiz) => einzelton.umschalten(`notiz:${n.id}`, tapi.aufnahmeTonAdresse(n.id));
  const lauf = (a: Laufend) => (a.zustand === "wartet" ? "wartet" : a.fortschritt != null ? `${Math.round(a.fortschritt * 100)} %` : a.schritt.split(",")[0] || "läuft");
  const zweite = (n: Notiz) => n.fundstellen[0]?.ausschnitt || n.anfang || (n.auftrag ? "" : "Ohne Text");
</script>

<div class={["wh-blatt tn-liste", { telefon: geraet.mobil }]} bind:this={blatt} onscroll={() => (notizen.rollstelle = blatt?.scrollTop ?? 0)}>
  {#if nimmtAuf}
    <button class={["tn-zeile", { an: notizen.zeigtAufnahme && !geraet.mobil }]} onclick={onaufnahme}>
      <span class="tn-vorn"><span class="tn-punkt"></span></span><b>{fortsetzung.ziel?.name ?? "Neue Notiz"}</b><span class="tn-zahl">{marke(aufnahme.dauer_ms / 1000)}</span>
      <small>{aufnahme.mitschrift.at(-1)?.text ?? "hört zu ..."}</small><small class="tn-zahl">jetzt</small>
    </button>
  {/if}
  {#each liegend as g (g.id)}
    <div class="tn-zeile liegend">
      <span class="tn-vorn" title="Liegt nur auf diesem Gerät"><i class="fa-solid fa-mobile-screen"></i></span><b title={g.name}>{g.name.replace(/\.[^.]+$/, "")}</b><small>Nur auf diesem Gerät, {marke(g.dauer_ms / 1000)}</small>
      <span class={["tn-tasten", { "wh-telefon": geraet.mobil }]}>
        <button class="wh-taste quadrat" title="Hochladen" aria-label="{g.name} hochladen" disabled={!!sendet} onclick={() => onsenden(g)}><i class="fa-solid {sendet === g.id ? 'fa-circle-notch fa-spin' : 'fa-upload'}"></i></button>
        <HaltenTaste klasse="wh-taste quadrat" titel="{g.name} endgültig verwerfen: 1 Sekunde halten. Die Aufnahme liegt nur auf diesem Gerät." gesperrt={!!sendet} onausgeloest={() => onverwerfen(g)}><i class="fa-solid fa-trash-can"></i></HaltenTaste>
      </span>
    </div>
  {/each}
  {#each notizen.eintraege as n (n.id)}
    {@const dabei = auswahl?.includes(n.id)}
    <div class={["tn-zeile", { an: auswahl ? dabei : gewaehlt === n.id }]} role="button" tabindex="0" aria-pressed={auswahl ? dabei : undefined}
         onclick={() => onoeffnen(n)} onkeydown={(k) => k.key === "Enter" && k.target === k.currentTarget && onoeffnen(n)}>
      {#if auswahl}<span class="tn-vorn"><i class="{dabei ? 'fa-solid fa-square-check' : 'fa-regular fa-square'}"></i></span>
      {:else if n.art === "text"}<span class="tn-vorn" title="Nur Text"><i class="fa-solid fa-file-lines"></i></span>
      {:else}<button class="tn-vorn" title={spielt === n.id ? "Stopp" : "Anhören"} aria-label={spielt === n.id ? "Stopp" : `${n.name} anhören`} onclick={(k) => { k.stopPropagation(); anhoeren(n); }}><i class="fa-solid {spielt === n.id ? 'fa-stop' : 'fa-play'}"></i></button>{/if}
      <b title={n.name}>{n.name}</b><span class="tn-zahl">{n.dauer_s ? marke(n.dauer_s) : ""}</span>
      <small class={{ leise: !n.anfang && !n.fundstellen.length }}>{zweite(n)}</small><small class="tn-zahl" title={wann(n.aufgenommen_am)}>{n.auftrag ? lauf(n.auftrag) : kurzWann(n.aufgenommen_am)}</small>
    </div>
  {:else}
    {#if !nimmtAuf && !liegend.length}<p class="vt-leer">{notizen.gesamt === null ? (notizen.fehler ? "" : "Lädt ...") : notizen.suche || notizen.gefiltert ? "Nichts gefunden." : "Noch keine Notiz."}</p>{/if}
  {/each}
  {#if notizen.gesamt !== null && notizen.eintraege.length < notizen.gesamt}
    <Nachladen geladen={notizen.eintraege.length} gesamt={notizen.gesamt} laedt={notizen.laedt} fehler={notizen.fehler} onmehr={() => void notizen.mehr()} />
  {/if}
</div>
