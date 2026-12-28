<script lang="ts">
  // Alle Vertonungen (Entwurf 3, TV-29): links die Liste, rechts die Angaben der gewählten; am Telefon nacheinander.
  import { onMount, type Snippet } from "svelte";
  import { gehe, geraet, Suchfeld } from "appkern-oberflaeche";
  import { telefonkopf } from "../../lib/telefonkopf.svelte";
  import { liste } from "../../lib/vertonungen.svelte";
  import type { Vertonung } from "../../lib/vertonungstypen";
  import Abschnitte from "./Abschnitte.svelte";
  import Angaben from "./Angaben.svelte";
  import Listenfuss from "./Listenfuss.svelte";
  import Telefonzeile from "./Telefonzeile.svelte";
  import Zeile from "./Zeile.svelte";
  import Zustandsfilter from "./Zustandsfilter.svelte";

  let { offen = null }: { offen?: string | null } = $props();
  let blatt = $state<HTMLElement>();
  let suchfeld = $state<HTMLInputElement | null>(null);
  let sucht = $state(!!liste.suche);
  const quer = $derived(geraet.quer);
  const angehalten = $derived(liste.haltbar.length > 0 && liste.haltbar.every((q) => q.angehalten));
  // ohne Wahl steht rechts die erste Zeile, und die bleibt stehen, auch wenn sich die Liste umsortiert
  let vorwahl = $state<string | null>(null);
  $effect(() => { vorwahl ??= liste.eintraege[0]?.id ?? null; });
  const kennung = $derived(offen ?? (geraet.mobil ? null : vorwahl));

  onMount(() => {
    blatt?.scrollTo({ top: liste.rollstelle });
    return liste.verfolgen();
  });
  telefonkopf(() => kopf);

  const oeffnen = (v: Vertonung) => gehe(`vertonen/eintrag/${v.id}`, !geraet.mobil);
  const zusehen = (v: Vertonung) => gehe(`vertonen/zusehen/${v.id}`);
  const neu = () => gehe("vertonen/neu/vorlesen");
  function suchen() {
    sucht = !sucht;
    if (sucht) setTimeout(() => suchfeld?.focus());
    else if (liste.suche) { liste.suche = ""; liste.suchen(); }
  }
</script>

{#snippet suche()}<Suchfeld bind:wert={liste.suche} bind:feld={suchfeld} klasse="wh-suche" placeholder="Titel suchen" aria-label="Titel suchen" oninput={() => liste.suchen()} />{/snippet}
{#snippet stoerung()}{#if liste.stoerung}<span class="vl-stoerung" title={liste.stoerung} role="img" aria-label={liste.stoerung}><i class="fa-solid fa-triangle-exclamation"></i></span>{/if}{/snippet}
{#snippet halten(kurz: boolean)}
  {#if liste.haltbar.length}<button class={["wh-taste", { quadrat: kurz }]} title={angehalten ? "Wartende Videos laufen wieder an" : "Laufendes wird fertig, wartende Videos bleiben liegen"} aria-label={angehalten ? "Fortsetzen" : "Anhalten"} onclick={() => liste.anhalten(!angehalten)}><i class="fa-solid {angehalten ? 'fa-play' : 'fa-pause'}"></i>{#if !kurz}<span class="vl-haltwort">{angehalten ? "Fortsetzen" : "Anhalten"}</span>{/if}</button>{/if}
{/snippet}
{#snippet telefontasten()}
  <button class={["wh-taste quadrat", { an: sucht }]} title="Suchen" aria-label="Suchen" aria-pressed={sucht} onclick={suchen}><i class="fa-solid fa-magnifying-glass"></i></button>
  {@render halten(true)}
  <button class={["wh-taste quadrat", { an: liste.waehlt }]} title="Mehrere wählen" aria-label="Mehrere wählen" aria-pressed={liste.waehlt} onclick={() => (liste.waehlt ? liste.auswahlAufheben() : (liste.waehlt = true))}><i class="fa-solid fa-list-check"></i></button>
  <button class="wh-taste haupt quadrat" title="Vertonen" aria-label="Vertonen" onclick={neu}><i class="fa-solid fa-plus"></i></button>
{/snippet}
{#snippet kopf(marken: Snippet)}<div class="wh-kopfzeile"><b>Vertonungen</b>{@render stoerung()}{@render marken()}{@render telefontasten()}</div>{/snippet}

<div class={["vt-platz", { hoch: geraet.mobil && !quer, quer }]}>
  {#if !geraet.mobil}
    <div class="vt-leiste"><Zustandsfilter /><div class="vt-gruppe">{@render stoerung()}{@render halten(false)}{@render suche()}<button class="wh-taste haupt" onclick={neu}><i class="fa-solid fa-plus"></i>Vertonen</button></div></div>
  {:else if sucht}<div class="vt-suchzeile">{@render suche()}</div>{/if}
  {#if liste.fehler && liste.eintraege.length === 0}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{liste.fehler}</p>{/if}
  {#if geraet.mobil}
    <section class="vl-feld telefon">
      <div class="vl-rollen" bind:this={blatt} onscroll={() => (liste.rollstelle = blatt?.scrollTop ?? 0)}>
        <Abschnitte>{#snippet zeile(v)}<Telefonzeile {v} onoeffnen={() => oeffnen(v)} onzusehen={() => zusehen(v)} />{/snippet}</Abschnitte>
      </div>
      {#if liste.waehlt}<Listenfuss />{:else}<Zustandsfilter telefon />{/if}
    </section>
  {:else}
    <div class="vl-zwei">
      <section class="vl-feld">
        <div class="vl-rollen" bind:this={blatt} onscroll={() => (liste.rollstelle = blatt?.scrollTop ?? 0)}>
          <div class="vl-zeile kopf"><input type="checkbox" class="vl-haken" aria-label="Alle wählen" checked={liste.gewaehlt.size > 0} indeterminate={liste.gewaehlt.size > 0} onchange={() => liste.alleWaehlen()} /><span></span><span>Titel</span><span>Tonspuren</span><span class="vl-zahl">Größe</span><span class="vl-datum vl-zahl">Datum</span><span>Status</span><span></span><span></span><span></span></div>
          <Abschnitte>{#snippet zeile(v)}<Zeile {v} offen={v.id === kennung} onoeffnen={() => oeffnen(v)} onzusehen={() => zusehen(v)} />{/snippet}</Abschnitte>
        </div>
        <Listenfuss />
      </section>
      <section class="vl-feld">{#if kennung}{#key kennung}<Angaben id={kennung} onweg={() => { vorwahl = null; if (offen) gehe("vertonen", true); }} />{/key}{:else}<p class="vt-leer">{liste.gesamt === 0 ? "" : "Eintrag wählen."}</p>{/if}</section>
    </div>
  {/if}
  {#if quer}<div class="wh-querleiste">{@render telefontasten()}</div>{/if}
</div>
