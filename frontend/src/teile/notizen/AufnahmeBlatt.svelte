<script lang="ts">
  // Aufnehmen: vorher Ordner, Mikrofon und Tonqualität mit dem, was sie kostet; währenddessen Uhr, Pegel und Mitschrift.
  // Die runde Taste startet und beendet am Telefon an derselben Stelle. Jedes Stück liegt sofort auf dem Gerät und gleich
  // danach auf dem Server; "Fertig" lässt es dort zusammensetzen und nimmt den mitgehörten Text als Text der Notiz.
  import { onDestroy, onMount, tick } from "svelte";
  import { aufnahme, aufnahmeAbbrechen, aufnahmeAbschliessen, aufnahmeBeenden, aufnahmeFortsetzen, aufnahmeMarker, aufnahmePause, Auswahl, gehe, geraet, geraeteLaden, groesse, HaltenTaste, marke, mitschriftAbwarten, quelleWechseln, Tafel, tonVerbrauch, tonZiel } from "appkern-oberflaeche";
  import { einstellungWert } from "../../lib/api";
  import { aufnehmenFuer, belegt, belegtFuer, mikrofon } from "../../lib/mikrofon.svelte";
  import { notizen } from "../../lib/notizen.svelte";
  import { hoechstens, spanne, tonname, tonwahl } from "../../lib/tonwahl";
  import * as tapi from "../../transkription/lib/api";
  import { fortsetzung } from "../../transkription/lib/fortsetzung.svelte";
  import * as wege from "../../transkription/lib/wege";
  import Tonangaben from "./Tonangaben.svelte";
  import Tonwerte from "./Tonwerte.svelte";

  let { onfertig, onfehler }: { onfertig: (id: string) => void; onfehler: (meldung: string) => void } = $props();

  const PLATZ_MS = 20_000;                            // so oft wird der freie Platz während der Aufnahme nachgemessen
  let text = $state<HTMLElement>();
  let qualitaet = $state(false);                      // Telefon: die Tonqualität von unten
  const laeuft = $derived(belegtFuer("notiz"));
  const speichert = $derived(mikrofon.speichert);
  const ziel = $derived(fortsetzung.ziel);
  const ordner = $derived(notizen.neu.ordner ?? notizen.filter.ordner ?? "");
  const ordnerwahl = $derived([{ wert: "", titel: "Ohne Ordner" }, ...notizen.ordner.map((o) => ({ wert: o.ordner, titel: o.ordner }))]);
  const mikrofone = $derived([{ wert: "", titel: "Standard" }, ...aufnahme.geraete.filter((g) => g.id && g.id !== "default").map((g) => ({ wert: g.id, titel: g.name }))]);
  const nurMono = $derived((aufnahme.geraete.find((g) => g.id === (aufnahme.geraet || "default"))?.kanaele ?? aufnahme.kanaele) === 1);
  const vorgabe = $derived(tonZiel({ ...tonwahl.wahl, kanaele: nurMono ? 1 : tonwahl.wahl.kanaele }));
  const tonziel = $derived((laeuft && aufnahme.ziel) || vorgabe);
  const ton = $derived(tonname(tonwahl.wahl, tonziel.kanaele));
  const verbrauch = $derived(tonVerbrauch(tonziel));
  const lage = $derived(speichert ? "Speichert ..." : aufnahme.pausiert ? "Pause" : aufnahme.signal === "still" ? "Vom Mikrofon kommt nichts" : aufnahme.live ? aufnahme.liveStand || "hört zu ..." : "Ohne Mitschrift");

  onMount(() => {
    void geraeteLaden();
    void tonwahl.messen();
    const uhr = setInterval(() => void tonwahl.messen(), PLATZ_MS);
    return () => clearInterval(uhr);
  });
  onDestroy(() => (notizen.menue = false));
  $effect(() => {
    void aufnahme.mitschrift.length;
    void tick().then(() => text?.scrollTo({ top: text.scrollHeight }));
  });

  async function fertig() {
    mikrofon.speichert = true;
    const an = fortsetzung.ziel;
    try {
      const f = await aufnahmeBeenden(notizen.neu.name);
      if (!f) return;
      const id = await aufnahmeAbschliessen(f.info.id);   // angekommen: auf dem Gerät nicht mehr nötig
      if (!id) throw new Error("es kam kein Ton an");
      if (!an) {
        await mitschriftAbwarten();
        if (aufnahme.mitschrift.length) {
          const sprache = (await einstellungWert<string>("hoer_sprache").catch(() => null)) ?? "de";
          await tapi.ausMitschrift({ quelle_id: id, name: f.info.name.replace(/\.[^.]+$/, ""), sprache: sprache === "auto" ? "de" : sprache, stuecke: $state.snapshot(aufnahme.mitschrift) });
        }
      }
      notizen.neu = { name: "", ordner: null };
      onfertig(id);
    } catch (f) {
      onfehler((f as Error).message);
    } finally {
      fortsetzung.ziel = null;
      mikrofon.speichert = false;
    }
  }

  async function abbrechen() {
    await aufnahmeAbbrechen();
    fortsetzung.ziel = null;
    notizen.menue = false;
  }
  const starten = () => { qualitaet = false; void aufnehmenFuer("notiz"); };
</script>

{#snippet ordnerfeld(sperren: boolean)}{#if sperren}<div class="wh-feld tn-festfeld"><i class="fa-solid fa-folder"></i><span>{ziel ? "Wie bisher" : ordner || "Ohne Ordner"}</span></div>{:else}<div class="wh-feld"><Auswahl wert={ordner} optionen={ordnerwahl} titel="Ordner" symbol="fa-folder" onwahl={(o) => (notizen.neu.ordner = o)} /></div>{/if}{/snippet}
{#snippet mikrofonfeld()}<div class="wh-feld"><Auswahl wert={aufnahme.geraet} optionen={mikrofone} titel="Mikrofon" symbol="fa-microphone" onwahl={(g) => void quelleWechseln(g)} /></div>{/snippet}
{#snippet markentaste()}<button class={["wh-taste", { quadrat: geraet.mobil }]} title="Marke setzen" aria-label="Marke setzen" disabled={speichert} onclick={aufnahmeMarker}><i class="fa-solid fa-bookmark"></i>{geraet.mobil ? "" : "Marke"}{#if aufnahme.marker.length}<span class="wh-zahl">{aufnahme.marker.length}</span>{/if}</button>{/snippet}
{#snippet pausentaste()}<button class={["wh-taste", { quadrat: geraet.mobil }]} title={aufnahme.pausiert ? "Weiter" : "Pause"} aria-label={aufnahme.pausiert ? "Weiter" : "Pause"} disabled={speichert} onclick={aufnahmePause}><i class="fa-solid {aufnahme.pausiert ? 'fa-play' : 'fa-pause'}"></i>{geraet.mobil ? "" : aufnahme.pausiert ? "Weiter" : "Pause"}</button>{/snippet}
{#snippet starttaste()}<button class="tn-rund" title={belegt() ? "Es läuft schon eine Aufnahme" : "Aufnehmen"} aria-label="Aufnehmen" disabled={belegt()} onclick={starten}><i class="fa-solid fa-microphone"></i></button>{/snippet}

<div class={["tn-zwei tn-aufnehmen", { laeuft }]}>
  <section class={["wh-blatt tn-aufnahme", { telefon: geraet.mobil }]} aria-label="Aufnahme">
    {#if !geraet.mobil}
      <div class="tn-kopf">
        {#if ziel}<h2 title={ziel.name}>Weiter in {ziel.name}</h2>{:else}<input class="tn-name" maxlength="120" bind:value={notizen.neu.name} placeholder="Neue Notiz" aria-label="Name der Notiz" />{/if}
        {#if laeuft}
          <button class={["wh-taste", { an: aufnahme.live }]} title={aufnahme.live ? "Mitschrift an" : "Mitschrift aus"} aria-pressed={aufnahme.live} onclick={() => (aufnahme.live = !aufnahme.live)}><i class="fa-solid fa-closed-captioning"></i>Mitschrift</button>
          <HaltenTaste klasse="wh-taste quadrat" titel="Aufnahme verwerfen: 1 Sekunde halten. Nichts wird gespeichert." gesperrt={speichert} onausgeloest={abbrechen}><i class="fa-solid fa-trash-can"></i></HaltenTaste>
        {/if}
      </div>
    {/if}
    {#if aufnahme.fehler}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{aufnahme.fehler}</p>{/if}
    {#if laeuft && aufnahme.signal === "angehalten"}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>Der Browser hält das Mikrofon an.<button class="wh-taste" onclick={() => void aufnahmeFortsetzen()}>Fortsetzen</button></p>{/if}
    {#if laeuft}
      <div class="tn-stand">
        <span class={["tn-punkt", { pause: aufnahme.pausiert }]}></span><span class="tn-uhr">{marke(aufnahme.dauer_ms / 1000)}</span>
        <span class="tn-pegel" aria-hidden="true">{#each aufnahme.pegel as p, i (i)}<i style:height="{Math.max(6, p)}%"></i>{/each}</span>
        {#if geraet.mobil}<small class="wh-zahl">{groesse(aufnahme.groesse)} {aufnahme.gesichert === null ? "belegt" : aufnahme.gesichert ? "gesichert" : "nur am Gerät"}{tonwahl.frei === null ? "" : `, reicht noch ${spanne(tonwahl.frei / verbrauch, true)}`}</small>{/if}
      </div>
      <div class="tn-text" bind:this={text}>
        {#each aufnahme.mitschrift as s, i (i)}<div class="tn-satz"><span>{marke((ziel?.ab_s ?? 0) + s.start)}</span><div>{s.text}</div></div>{/each}
        <div class="tn-satz"><span>{marke((ziel?.ab_s ?? 0) + aufnahme.dauer_ms / 1000)}</span><div class="wh-leise">{lage}</div></div>
      </div>
      <div class="tn-aufnahmetasten">
        {@render markentaste()}
        {#if geraet.mobil}<button class="tn-rund" title="Fertig" aria-label="Fertig" disabled={speichert} onclick={() => void fertig()}><i class="fa-solid {speichert ? 'fa-circle-notch fa-spin' : 'fa-check'}"></i></button>{/if}
        {@render pausentaste()}
        {#if !geraet.mobil}<button class="wh-taste haupt" disabled={speichert} onclick={() => void fertig()}><i class="fa-solid {speichert ? 'fa-circle-notch fa-spin' : 'fa-check'}"></i>Fertig</button>{/if}
      </div>
    {:else}
      {#if geraet.mobil}<div class="tn-vorher">{@render ordnerfeld(false)}{@render mikrofonfeld()}</div>{/if}
      <div class="tn-bereit">
        <span class="tn-uhr">00:00</span>
        {#if geraet.mobil}
          <span class="tn-tonzeile wh-telefon"><button class="wh-taste" data-tafeltaste title="Tonqualität" aria-expanded={qualitaet} onclick={() => (qualitaet = !qualitaet)}><i class="fa-solid fa-sliders"></i>{ton}</button><small class="wh-zahl">{hoechstens(tonziel)}{groesse(verbrauch * 60)} je Minute{tonwahl.frei === null ? "" : `, reicht für ${spanne(tonwahl.frei / verbrauch, true)}`}</small></span>
        {/if}
        {@render starttaste()}
      </div>
    {/if}
  </section>
  {#if !geraet.mobil}
    <aside class="wh-blatt tn-tonspalte" aria-label="Tonqualität">
      <div class="tn-angabe"><span>Ordner</span>{@render ordnerfeld(laeuft && !!ziel)}</div>
      <div class="tn-angabe"><span>Mikrofon</span>{@render mikrofonfeld()}</div>
      {#if laeuft}<div class="tn-angabe"><span>Ton</span><b>{ton}</b></div>{:else}<Tonangaben {nurMono} />{/if}
      <Tonwerte ziel={tonziel} />
    </aside>
  {/if}
</div>

{#if geraet.mobil && qualitaet && !laeuft}
  <div class="tn-dunkel"></div>
  <Tafel titel="Tonqualität" klasse="tn-bogen" onschliessen={() => (qualitaet = false)}><div class="wh-telefon tn-bogeninhalt tn-tonbogen"><div class="tn-bogenteil"><Tonangaben {nurMono} /></div><Tonwerte ziel={tonziel} /></div></Tafel>
{/if}
{#if geraet.mobil && laeuft && notizen.menue}
  <div class="tn-dunkel"></div>
  <Tafel titel="Aufnahme" zeigen={false} klasse="tn-bogen" onschliessen={() => (notizen.menue = false)}>
    {#if !ziel}<input class="wh-eingabe tn-bogenname" maxlength="120" bind:value={notizen.neu.name} placeholder="Name der Notiz" aria-label="Name der Notiz" />{/if}
    <div class="tn-vorher">{@render ordnerfeld(!!ziel)}{@render mikrofonfeld()}</div>
    <div class="tn-menue">
      <button role="switch" aria-checked={aufnahme.live} onclick={() => (aufnahme.live = !aufnahme.live)}><i class="fa-solid fa-closed-captioning"></i>Mitschrift<i class={["tn-schalter", { an: aufnahme.live }]}></i></button>
      <button onclick={() => { notizen.menue = false; gehe(wege.LISTE, true); }}><i class="fa-solid fa-list-ul"></i>Notizen ansehen<small>nimmt weiter auf</small></button>
      <HaltenTaste titel="Aufnahme verwerfen: 1 Sekunde halten. Nichts wird gespeichert." gesperrt={speichert} onausgeloest={abbrechen}><i class="fa-solid fa-trash-can"></i>Verwerfen<small>1 s halten</small></HaltenTaste>
    </div>
  </Tafel>
{/if}
