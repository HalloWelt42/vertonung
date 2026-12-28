<script lang="ts">
  // Alles zu einer Vertonung: Tonspuren, Grund bei Resten, Ablageort und was man mit ihr tun kann
  import type { Snippet } from "svelte";
  import { gehe, geraet, marke, seitenFehler, wann, zurueck } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { telefonkopf } from "../../lib/telefonkopf.svelte";
  import { ARTEN } from "../../lib/typen";
  import { liste } from "../../lib/vertonungen.svelte";
  import { dort, fertig, inArbeit, type Vertonung } from "../../lib/vertonungstypen";
  import Loeschtaste from "./Loeschtaste.svelte";
  import NeuVertonen from "./NeuVertonen.svelte";
  import Status from "./Status.svelte";
  import Tonspuren from "./Tonspuren.svelte";
  import Vergleich from "./Vergleich.svelte";
  import { folgeDesLoeschens } from "./vorgaenge";

  let { id, onweg }: { id: string; onweg: () => void } = $props();
  let geholt = $state.raw<Vertonung | null>(null);
  let fehler = $state("");
  let vergleicht = $state(false);
  // die Zeile der Liste ist immer die frischeste; steht sie nicht darin (Filter, Verweis von außen), wird sie geholt
  const v = $derived(liste.eintraege.find((e) => e.id === id) ?? geholt);
  const video = $derived(v?.art === "video");

  $effect(() => { if (!liste.eintraege.some((e) => e.id === id)) void holen(); });
  async function holen() {
    try { geholt = await api.vertonung(id); fehler = ""; }
    catch (f) { geholt = null; fehler = seitenFehler(f); }
  }
  async function loeschen() { if (v && (await liste.loeschen([v.id]))) onweg(); }
  const saetze = () => v?.plan_id && gehe(`vertonen/${v.plan_id}${v.anfrage_id ? `/anfrage/${v.anfrage_id}` : ""}`);
  const zusehen = () => gehe(`vertonen/zusehen/${id}`);
  const erneut = () => liste.tun(() => api.erneutVersuchen(id));
  telefonkopf(() => kopf);
</script>

{#snippet kopf(marken: Snippet)}<div class="wh-kopfzeile"><button class="wh-taste quadrat still" title="Zurück" aria-label="Zurück" onclick={() => zurueck("vertonen")}><i class="fa-solid fa-chevron-left"></i></button><b>{v?.name ?? ""}</b>{@render marken()}{#if v && v.zustand !== "laeuft"}<Loeschtaste klasse="quadrat" folge={folgeDesLoeschens([v])} tun={loeschen} />{/if}</div>{/snippet}

{#if v}
  <div class="vl-rollen">
    {#if v.bild && v.zustand !== "reste"}<div class="vl-gross" style:background-image="url({api.bildAdresse(dort(v))})">{#if v.seite}<a class="wh-taste haupt" href={v.seite} target="_blank" rel="noreferrer"><i class="fa-solid fa-play"></i>Video öffnen</a>{/if}</div>{/if}
    <div class="vl-innen">
      <div>{#if !geraet.mobil}<h2>{v.name}</h2>{/if}<p class="vl-leise">{[v.zusatz, v.dauer_s ? marke(v.dauer_s) : "", video ? "" : ARTEN[v.art as keyof typeof ARTEN].titel].filter(Boolean).join(" · ")}</p></div>
      {#if inArbeit(v)}
        <div><Status {v} />{#if v.lauf?.schritt}<p class="vl-leise">{v.lauf.schritt}</p>{/if}</div>
        <div class="vl-reihe">{#if v.zustand === "laeuft"}<button class="wh-taste" onclick={zusehen}><i class="fa-solid fa-eye"></i>Zusehen</button>{/if}<button class="wh-taste" onclick={() => liste.tun(() => api.laufAbbrechen(id))}><i class="fa-solid fa-xmark"></i>Abbrechen</button></div>
      {/if}
      {#if v.zustand === "reste"}
        <div><p class="vl-grund">{v.grund}</p><p class="vl-leise">{wann(v.datum)}</p></div>
        <div class="vl-reihe"><button class="wh-taste" onclick={erneut}><i class="fa-solid fa-rotate-right"></i>{video || v.lauf ? "Erneut versuchen" : "Sprechen"}</button>{#if v.plan_id}<button class="wh-taste" onclick={saetze}><i class="fa-solid fa-pen"></i>Sätze</button>{/if}</div>
      {/if}
      {#if v.spuren.length}
        <div>
          <div class="vl-reihe oben"><h3>{v.spuren.length > 1 ? "Tonspuren" : "Tonspur"}</h3><span class="wh-luft"></span>
            {#if video}<button class={["wh-taste", vergleicht ? "an" : "still"]} aria-pressed={vergleicht} title="Original und Tonspuren abwechselnd hören" onclick={() => (vergleicht = !vergleicht)}><i class="fa-solid fa-code-compare"></i>Vergleichen</button>{/if}
            {#if v.art === "zeitgenau"}<button class="wh-taste still" title="Wer wann spricht und wie es passt" onclick={zusehen}><i class="fa-solid fa-chart-gantt"></i>Zeitachse</button>{/if}
            {#if v.plan_id && fertig(v)}<button class="wh-taste still" title="Text und Stimme je Satz ändern" onclick={saetze}><i class="fa-solid fa-pen"></i>Sätze</button>{/if}</div>
          {#if vergleicht && video}<Vergleich {v} />{/if}
          <Tonspuren {v} ongeaendert={() => void holen()} />
        </div>
      {/if}
      {#if v.pfad}<p class="vl-pfad">{v.pfad}</p>{/if}
      {#if video && !inArbeit(v)}<div><NeuVertonen {v} ongeaendert={() => void holen()} /></div>{/if}
    </div>
  </div>
{:else}<p class="vt-leer">{fehler || "Lädt ..."}</p>{/if}
