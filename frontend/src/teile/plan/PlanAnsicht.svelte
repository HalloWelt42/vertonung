<script lang="ts">
  // Ein Plan als Textbuch (Entwurf A, HELF-630): oben die Rollen als Farbfelder, das Blatt mit den Sätzen, unten der
  // Spieler. Am Telefon gehört die Fläche dem Text: Tasten im Kopf (quer daneben), alles Übrige in Tafeln.
  import { onMount, untrack, type Snippet } from "svelte";
  import { geraet, Spieler, Tafel, zurueck, type Auftrag } from "appkern-oberflaeche";
  import { WIEDERGABETEMPI } from "../../lib/auswahlen";
  import { Planwerk } from "../../lib/plan.svelte";
  import { telefonkopf } from "../../lib/telefonkopf.svelte";
  import Bericht from "./Bericht.svelte";
  import Mitnehmen from "./Mitnehmen.svelte";
  import Plantasten, { type Plantafel } from "./Plantasten.svelte";
  import Satzfilter from "./Satzfilter.svelte";
  import Satzleiste from "./Satzleiste.svelte";
  import Satzliste from "./Satzliste.svelte";
  import Sprechfelder from "./Sprechfelder.svelte";
  import Sprechtaste from "./Sprechtaste.svelte";
  import Stimmfelder from "./Stimmfelder.svelte";

  let { id, anfrage = null, laufend = null }: { id: string; anfrage?: string | null; laufend?: Auftrag | null } = $props();
  const werk = untrack(() => new Planwerk(id, anfrage, () => laufend));
  let spieler = $state<Spieler>();
  let tafel = $state<Plantafel>(null);
  let bericht = $state(false);
  let technik = $state(false);

  onMount(() => void werk.laden());

  // Ein Lauf endet: Stände, Bericht und Ergebnis neu holen
  let warLaufend = false;
  $effect(() => {
    if (laufend) warLaufend = true;
    else if (warLaufend) {
      warLaufend = false;
      void werk.laden();
    }
  });
  telefonkopf(() => kopf);
</script>

{#snippet kopf(marken: Snippet)}<Plantasten {werk} bind:tafel {marken} />{/snippet}

{#snippet abspielen(eng: boolean)}
  {#if werk.ergebnis}
    <Spieler bind:this={spieler} src={werk.ergebnisAdresse()} dauer={werk.ergebnis.dauer_s} wellenform={werk.ergebnis.wellenform} spur={werk.lage}
             bind:zeit={werk.zeit} bind:laeuft={werk.spielt} bind:tempo={werk.tempo} flach kompakt={eng} zusatz={eng ? undefined : rechnertasten} />
  {:else}
    <div class={["vt-fuss", { eng }]}><b>{werk.plan?.abschnitte.length} Sätze</b><span class="wh-leise">noch nicht gesprochen</span><span class="wh-luft"></span>{#if !eng}{@render berichttaste()}{/if}</div>
  {/if}
{/snippet}

{#snippet berichttaste()}
  <button class={["wh-taste quadrat", { an: bericht }]} data-tafeltaste title="Bericht" aria-label="Bericht" aria-expanded={bericht} onclick={() => (bericht = !bericht)}><i class="fa-solid fa-clipboard-check"></i></button>
{/snippet}
{#snippet rechnertasten()}<Mitnehmen {werk} />{@render berichttaste()}{/snippet}

<div class={["vt-platz", { hoch: geraet.mobil && !geraet.quer, quer: geraet.quer }]}>
  {#if !geraet.mobil}
    <div class="vt-leiste">
      <button class="wh-taste quadrat" title="Zurück" aria-label="Zurück" onclick={() => zurueck("vertonen")}><i class="fa-solid fa-chevron-left"></i></button>
      <h1 title={werk.plan?.name}>{werk.plan?.name ?? ""}</h1>
      {#if werk.plan}
        <div class="vt-rollenfelder">
          <Stimmfelder {werk} />
          {#if werk.art === "vorlesen"}<Sprechfelder {werk} />{/if}
          {#if werk.art === "dialog"}<button class={["wh-taste quadrat", { an: technik }]} data-tafeltaste title="Sprechtempo & Format" aria-label="Sprechtempo & Format" aria-expanded={technik} onclick={() => (technik = !technik)}><i class="fa-solid fa-gauge"></i></button>
            {#if technik}<Tafel titel="Sprechtempo & Format" zeigen={false} klasse="vt-technik" onschliessen={() => (technik = false)}><Sprechfelder {werk} /></Tafel>{/if}{/if}
        </div>
        <div class="vt-gruppe"><Satzfilter {werk} /><Sprechtaste {werk} /></div>
      {/if}
    </div>
  {/if}
  {#if werk.fehler}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{werk.fehler}</p>{/if}
  {#if !werk.plan}<div class="wh-blatt"><p class="vt-leer">{werk.fehler ? "" : "Lädt ..."}</p></div>
  {:else}
    <Satzliste {werk} telefon={geraet.mobil} />
    {#if geraet.mobil}
      <div class={["vt-unten", { satz: werk.gewaehlt != null }]}>
        <div class="vt-spielort">{@render abspielen(true)}</div>
        <Satzleiste {werk} onabhier={(t) => spieler?.springe(t, true)} />
      </div>
    {:else}{@render abspielen(false)}{/if}
  {/if}

  {#if bericht && werk.plan && !geraet.mobil}<Tafel titel="Bericht" klasse="vt-berichttafel" onschliessen={() => (bericht = false)}><Bericht {werk} /></Tafel>{/if}
  {#if geraet.quer}<Plantasten {werk} quer bind:tafel />{/if}
  {#if tafel && werk.plan && geraet.mobil}
    <Tafel titel={tafel === "stimmen" ? "Stimmen" : werk.plan.name} zeigen={tafel === "mehr"} klasse="vt-telefontafel" onschliessen={() => (tafel = null)}>
      {#if tafel === "stimmen"}
        <div class="vt-felder"><Stimmfelder {werk} zweizeilig /><Sprechfelder {werk} zweizeilig /></div>
      {:else}
        <div class="wh-telefon vt-mehr">
          <Satzfilter {werk} />
          {#if werk.plan.ausgangssprache && !geraet.quer}<button class={["wh-taste", { an: werk.mitOriginal }]} aria-pressed={werk.mitOriginal} onclick={() => (werk.mitOriginal = !werk.mitOriginal)}><i class="fa-solid fa-language"></i>Original</button>{/if}
          {#if werk.ergebnis}
            <span class="wh-wahl" role="group" aria-label="Tempo der Wiedergabe">{#each WIEDERGABETEMPI as t (t)}<button class={{ an: werk.tempo === t }} aria-pressed={werk.tempo === t} onclick={() => (werk.tempo = t)}>{String(t).replace(".", ",")}x</button>{/each}</span>
            <div class="wh-tafel-zeile"><Mitnehmen {werk} beschriftet /></div>
          {/if}
        </div>
        <Bericht {werk} />
      {/if}
    </Tafel>
  {/if}
</div>
