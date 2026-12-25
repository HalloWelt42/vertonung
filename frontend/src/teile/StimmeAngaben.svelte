<script lang="ts">
  // Angaben einer Stimme: Name, Bereich, Sprache, bekannt als, Referenztext, Herkunft. Gespeichert wird erst mit der
  // Taste; in den Papierkorb kommt sie durch eine Sekunde Halten.
  import { geraet, HaltenTaste } from "appkern-oberflaeche";
  import { untrack } from "svelte";
  import * as api from "../lib/api";
  import { SPRACHWAHL } from "../lib/auswahlen";
  import { sekunden, type Bereich, type Stimme, type StimmAngaben } from "../lib/typen";
  import Feld from "./Feld.svelte";

  let { stimme, spielt, onanhoeren, ongespeichert, ongeloescht }: {
    stimme: Stimme; spielt: boolean; onanhoeren: (s: Stimme) => void; ongespeichert: (s: Stimme) => Promise<void>; ongeloescht: (s: Stimme) => Promise<void> } = $props();

  const BEREICHE: { wert: Bereich; titel: string }[] = [{ wert: "privat", titel: "Privat" }, { wert: "fremd", titel: "Fremd" }];
  let angaben = $state<StimmAngaben | null>(untrack(() => $state.snapshot(stimme.angaben) as StimmAngaben | null));
  let bekannt = $state("");
  let fehler = $state("");
  let speichert = $state(false);
  const geaendert = $derived(!!angaben && (!!bekannt.trim() || JSON.stringify(angaben) !== JSON.stringify(stimme.angaben)));
  const sprachen = $derived(angaben && !SPRACHWAHL.some((s) => s.wert === angaben!.sprache) ? [...SPRACHWAHL, { wert: angaben.sprache, titel: angaben.sprache || "keine" }] : SPRACHWAHL);

  function hinzu() {
    const neu = bekannt.trim();
    if (angaben && neu && !angaben.bekannt_als.includes(neu)) angaben.bekannt_als.push(neu);
    bekannt = "";
  }

  async function speichern() {
    if (!angaben) return;
    hinzu();
    fehler = "";
    speichert = true;
    try {
      const neu = await api.stimmeAendern(stimme.id, $state.snapshot(angaben) as StimmAngaben);
      if (neu.angaben) angaben = neu.angaben;
      await ongespeichert(neu);
    } catch (f) {
      fehler = (f as Error).message;
    } finally {
      speichert = false;
    }
  }

  async function loeschen() {
    fehler = "";
    try {
      await api.stimmeLoeschen(stimme.id);
      await ongeloescht(stimme);
    } catch (f) {
      fehler = (f as Error).message;
    }
  }
</script>

{#snippet probe()}
  {#if stimme.bereich !== "katalog"}<button class="wh-taste" title={spielt ? "Stopp" : "Probe anhören"} onclick={() => onanhoeren(stimme)}><i class="fa-solid {spielt ? 'fa-stop' : 'fa-play'}"></i>{sekunden(stimme.dauer_s) || "Probe"}</button>{/if}
{/snippet}

<aside class="vt-karte">
  {#if !geraet.mobil}<div class="vt-kartenkopf"><h2>{stimme.name}</h2>{@render probe()}</div>{/if}
  {#if fehler}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{fehler}</p>{/if}
  {#if angaben}
    <label class="wh-schreibfeld"><span>Name</span><input bind:value={angaben.name} /></label>
    <div class="vt-paar">
      <Feld name="Bereich" wert={angaben.bereich} optionen={BEREICHE} farbe={1} zweizeilig onwahl={(b) => { if (angaben) angaben.bereich = b; }} />
      <Feld name="Sprache" wert={angaben.sprache} optionen={sprachen} farbe={2} zweizeilig onwahl={(s) => { if (angaben) angaben.sprache = s; }} />
    </div>
    <label class="wh-schreibfeld"><span>Bekannt als</span><input bind:value={bekannt} placeholder="weiterer Name" onkeydown={(k) => { if (k.key === "Enter") { k.preventDefault(); hinzu(); } }} /></label>
    {#if angaben.bekannt_als.length}<div class={["vt-namen", { "wh-telefon": geraet.mobil }]}>{#each angaben.bekannt_als as b (b)}<button class="wh-taste" title="{b} entfernen" aria-label="{b} entfernen" onclick={() => { if (angaben) angaben.bekannt_als = angaben.bekannt_als.filter((x) => x !== b); }}>{b}<i class="fa-solid fa-xmark"></i></button>{/each}</div>{/if}
    <label class="wh-schreibfeld"><span>Referenztext</span><textarea rows="4" title="Was in der Probe gesagt wird" bind:value={angaben.referenztext}></textarea></label>
    {#if angaben.herkunft?.pfad}<p class="vt-herkunft" title={angaben.herkunft.pfad}>{angaben.herkunft.pfad}</p>{/if}
    <div class={["vt-kartentasten", { "wh-telefon": geraet.mobil }]}>
      <button class="wh-taste an" disabled={!geaendert || speichert || !angaben.name.trim()} onclick={speichern}>Speichern</button>
      {#if geraet.mobil}{@render probe()}{/if}
      <span class="wh-luft"></span>
      <HaltenTaste klasse="wh-taste quadrat" titel="In den Papierkorb: 1 Sekunde halten. Probe, Angaben und Originalaufnahme gehen zusammen, zurückholen geht in der Kellerwolke." onausgeloest={loeschen}><i class="fa-solid fa-trash-can"></i></HaltenTaste>
    </div>
  {:else}<p class="wh-leise">Feste Stimme des Sprechdienstes, ohne eigene Probe.</p>{/if}
</aside>
