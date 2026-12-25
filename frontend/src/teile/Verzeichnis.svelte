<script lang="ts">
  // Alle Vertonungen, eine Zeile je Plan; weitere kommen beim Rollen nach. Ein Klick öffnet den Plan, die Taste rechts
  // spielt sein Ergebnis.
  import { onMount, type Snippet } from "svelte";
  import { einzelton, gehe, geraet, marke, Nachladen, Suchfeld, Tafel, wann } from "appkern-oberflaeche";
  import * as api from "../lib/api";
  import { anteil, laufend, laufText } from "../lib/laufend.svelte";
  import { telefonkopf } from "../lib/telefonkopf.svelte";
  import { ARTEN, kurzWann, type Art, type Eintrag } from "../lib/typen";
  import { liste } from "../lib/verzeichnis.svelte";

  let blatt = $state<HTMLElement>();
  let suchfeld = $state<HTMLInputElement | null>(null);
  let tafel = $state<"neu" | "filter" | null>(null);
  let sucht = $state(!!liste.suche);          // quer: das Suchfeld steht nur da, wenn man sucht
  const arten = Object.entries(ARTEN) as [Art, (typeof ARTEN)[Art]][];
  const spielt = $derived(einzelton.kennung?.startsWith("ergebnis:") ? einzelton.kennung.slice(9) : null);
  const quer = $derived(geraet.quer);

  onMount(() => {
    void liste.laden().then(() => blatt?.scrollTo({ top: liste.rollstelle }));
    blatt?.scrollTo({ top: liste.rollstelle });
  });
  telefonkopf(() => kopf);

  const oeffnen = (e: Eintrag) => gehe(`vertonen/${e.id}${e.anfrage_id ? `/anfrage/${e.anfrage_id}` : ""}`);
  const anhoeren = (e: Eintrag) => einzelton.umschalten(`ergebnis:${e.id}`, api.ergebnisAdresse(e.id, e.anfrage_id, e.geaendert_am));
  const neu = (art: Art) => gehe(`vertonen/neu/${art}${art === "zeitgenau" ? "/kellerwolke" : ""}`);
  const stimmen = (e: Eintrag) => (e.art === "vorlesen" ? e.rollen.map((r) => r.stimme) : e.rollen.map((r) => r.name)).join(", ");
  const alleStimmen = (e: Eintrag) => e.rollen.map((r) => `${r.name}: ${r.stimme}`).join("\n");
  const ort = (e: Eintrag) => e.haupt_pfad.split("/").slice(0, -1).join("/");
  const umschalten = (t: "neu" | "filter") => (tafel = tafel === t ? null : t);

  function stand(e: Eintrag): { text: string; ernst: boolean } {
    if (!e.ergebnis_id) return { text: "offen", ernst: true };
    const geaendert = e.offen - e.veraltet;
    if (geaendert) return { text: `${geaendert} geändert`, ernst: true };
    const teile = [e.veraltet ? `${e.veraltet} älter` : "", e.hinweise ? `${e.hinweise} Hinweis${e.hinweise === 1 ? "" : "e"}` : ""].filter(Boolean);
    return { text: geraet.mobil ? teile[0] ?? "" : teile.join(", "), ernst: false };
  }

  function suchen() {
    sucht = !sucht;
    if (sucht) setTimeout(() => suchfeld?.focus());
    else if (liste.suche) { liste.suche = ""; liste.suchen(); }
  }
</script>

{#snippet artwahl()}
  <span class="wh-wahl"><button class={{ an: !liste.art }} aria-pressed={!liste.art} onclick={() => liste.filtern(null)}>Alle {liste.alle || ""}</button>
    {#each arten as [a, info] (a)}<button class={{ an: liste.art === a }} aria-pressed={liste.art === a} onclick={() => liste.filtern(a)}>{info.titel} {liste.zahlen[a] ?? 0}</button>{/each}</span>
{/snippet}
{#snippet suchen_()}<Suchfeld bind:wert={liste.suche} bind:feld={suchfeld} klasse="wh-suche" placeholder="Suchen" aria-label="Name suchen" oninput={() => liste.suchen()} />{/snippet}
{#snippet neutasten()}
  {#each arten as [a, info] (a)}<button class="wh-taste" title="{info.titel} anlegen" onclick={() => neu(a)}><i class="fa-solid {info.symbol}"></i>{info.titel}</button>{/each}
{/snippet}
{#snippet filtertaste()}<button class={["wh-taste quadrat", { an: tafel === "filter" || !!liste.art }]} data-tafeltaste title="Filter" aria-label="Filter" aria-expanded={tafel === "filter"} onclick={() => umschalten("filter")}><i class="fa-solid {liste.art ? ARTEN[liste.art].symbol : 'fa-filter'}"></i></button>{/snippet}
{#snippet neutaste()}<button class="wh-taste haupt quadrat" data-tafeltaste title="Neu" aria-label="Neu" aria-expanded={tafel === "neu"} onclick={() => umschalten("neu")}><i class="fa-solid fa-plus"></i></button>{/snippet}
{#snippet kopf(marken: Snippet)}<div class="wh-kopfzeile">{@render suchen_()}{@render marken()}{@render filtertaste()}{@render neutaste()}</div>{/snippet}

{#snippet hoertaste(e: Eintrag)}
  {#if e.ergebnis_id && !laufend[e.id]}
    <button class="wh-taste quadrat still" title={spielt === e.id ? "Stopp" : "Anhören"} aria-label={spielt === e.id ? "Stopp" : `${e.name} anhören`} onclick={(k) => { k.stopPropagation(); anhoeren(e); }}><i class="fa-solid {spielt === e.id ? 'fa-stop' : 'fa-play'}"></i></button>
  {:else}<span></span>{/if}
{/snippet}
{#snippet standfeld(e: Eintrag)}
  {@const a = laufend[e.id]}
  {#if a}<span class="vt-lauf" title={a.schritt}>{laufText(a)}<span class="vt-fortschritt"><b style:width="{anteil(a) ?? 0}%"></b></span></span>
  {:else}{@const s = stand(e)}<span class={["vt-stand", { ernst: s.ernst }]}>{s.text}</span>{/if}
{/snippet}

<div class={["vt-platz", { hoch: geraet.mobil && !quer, quer }]}>
  {#if !geraet.mobil}
    <div class="vt-leiste">{@render artwahl()}{@render suchen_()}<div class="vt-gruppe">{@render neutasten()}</div></div>
  {:else if quer && sucht}<div class="vt-suchzeile">{@render suchen_()}</div>{/if}
  {#if liste.fehler && liste.eintraege.length === 0}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{liste.fehler}</p>{/if}
  <div class={["wh-blatt vt-verzeichnis", { telefon: geraet.mobil }]} bind:this={blatt} onscroll={() => (liste.rollstelle = blatt?.scrollTop ?? 0)}>
    {#each liste.eintraege as e (e.id)}
      <div class="vt-eintrag" role="button" tabindex="0" onclick={() => oeffnen(e)} onkeydown={(k) => k.key === "Enter" && k.target === k.currentTarget && oeffnen(e)}>
        <i class="fa-solid {ARTEN[e.art].symbol} vt-art" title={ARTEN[e.art].titel}></i>
        <span class="vt-name" title={e.haupt_pfad}>{e.name}</span>
        {#if geraet.mobil}
          {@render standfeld(e)}
          <span class="vt-meta">{[stimmen(e), e.dauer_s ? marke(e.dauer_s) : "", kurzWann(e.geaendert_am)].filter(Boolean).join(" · ")}</span>
        {:else}
          <span class="vt-stimmen" title={alleStimmen(e)}>{stimmen(e)}</span>
          <span class="vt-ort" title={ort(e)}>{ort(e)}</span>
          <span class="vt-laenge">{e.dauer_s ? marke(e.dauer_s) : ""}</span>
          <span class="vt-wann" title={wann(e.geaendert_am)}>{kurzWann(e.geaendert_am)}</span>
          {@render standfeld(e)}
        {/if}
        {@render hoertaste(e)}
      </div>
    {:else}
      <p class="vt-leer">{liste.gesamt === null ? (liste.fehler ? "" : "Lädt ...") : liste.suche || liste.art ? "Nichts gefunden." : "Noch keine Vertonung."}</p>
    {/each}
    {#if liste.gesamt !== null && liste.eintraege.length < liste.gesamt}
      <Nachladen geladen={liste.eintraege.length} gesamt={liste.gesamt} laedt={liste.laedt} fehler={liste.fehler} onmehr={() => void liste.mehr()} />
    {/if}
  </div>
  {#if quer}<div class="wh-querleiste">{@render neutaste()}<button class={["wh-taste quadrat", { an: sucht }]} title="Suchen" aria-label="Suchen" aria-pressed={sucht} onclick={suchen}><i class="fa-solid fa-magnifying-glass"></i></button>{@render filtertaste()}</div>{/if}
  {#if tafel && geraet.mobil}
    <Tafel titel={tafel === "neu" ? "Neu" : "Filter"} zeigen={false} klasse="vt-telefontafel" onschliessen={() => (tafel = null)}>
      <div class="wh-telefon vt-stapel">
        {#if tafel === "neu"}{@render neutasten()}
        {:else}{#each [null, ...arten.map(([a]) => a)] as a (a ?? "alle")}
          <button class={["wh-taste", { an: liste.art === a }]} aria-pressed={liste.art === a} onclick={() => { liste.filtern(a); tafel = null; }}><i class="fa-solid {a ? ARTEN[a].symbol : 'fa-list'}"></i>{a ? ARTEN[a].titel : "Alle"}<span class="vt-rechts wh-zahl">{a ? liste.zahlen[a] ?? 0 : liste.alle}</span></button>{/each}{/if}
      </div>
    </Tafel>
  {/if}
</div>
