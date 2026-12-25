<script lang="ts">
  // Eine Vertonung anlegen. Vorlesen und Dialog: Text hier eingeben (er kommt nach Texte) oder als Datei aus der
  // Kellerwolke; Zeitgenau: Aufnahme mit Transkript oder Untertiteln aus der Kellerwolke, dann je Sprecher eine Stimme.
  // Gesprochen wird erst im Plan (Vorschau vor Anwenden).
  import { onDestroy, onMount, untrack, type Snippet } from "svelte";
  import { anfrage as anfrageHolen, Dateiwahl, gehe, geraet, navigation, zurueck, type WahlSeite } from "appkern-oberflaeche";
  import * as api from "../lib/api";
  import { FORMATE, SPRACHWAHL, SPRECHTEMPI } from "../lib/auswahlen";
  import { dateizweck } from "../lib/dateizweck";
  import { telefonkopf } from "../lib/telefonkopf.svelte";
  import { ARTEN, SPRACHEN, type Art, type Format, type Quellvorschau, type StimmWahl } from "../lib/typen";
  import Feld from "./Feld.svelte";
  import StimmFeld from "./StimmFeld.svelte";

  let { art, anfrage = null, ordner = null, kellerwolke = false }:
    { art: Art; anfrage?: string | null; ordner?: string | null; kellerwolke?: boolean } = $props();

  const ZEICHEN_JE_SEKUNDE = 16;             // ruhiges Vorlesen, für die ungefähre Dauer vor dem ersten Sprechen
  const NACHSEHEN_MS = 10_000;
  let name = $state("");
  let text = $state("");
  let stimme = $state<StimmWahl>({ art: "katalog", name: null });      // leer: die Vorgabe des Sprechdienstes
  let rollen = $state<Record<string, StimmWahl>>({});
  let format = $state<Format>("mp3");
  let tempo = $state(1);
  let sprache = $state("de");
  let ausgang = $state("en");
  let vorschau = $state<Quellvorschau | null>(null);
  let fehler = $state("");
  let legtAn = $state(false);
  let ohneText = $state<string | null>(null);      // Aufnahme ohne Transkript: ihre Kennung
  let transkribiert = $state(false);               // an die Transkription weitergegeben, wartet auf das Transkript
  let warteTakt: ReturnType<typeof setInterval> | undefined;
  let kette = $state<WahlSeite["kette"]>([]);

  // Rollen eines Dialogs aus dem Text (Zeilen "Name: Satz"), in der Reihenfolge ihres ersten Auftritts
  const dialogNamen = $derived([...new Set(text.split("\n").map((z) => z.match(/^\s*([^:\n]{1,40}?)\s*:\s*\S/)?.[1]?.trim()).filter((n): n is string => !!n))]);
  const namen = $derived(art === "dialog" ? dialogNamen : art === "zeitgenau" ? vorschau?.sprecher ?? [] : []);
  const saetze = $derived(vorschau ? vorschau.abschnitte : art === "dialog" ? text.split("\n").filter((z) => z.trim()).length : (text.match(/[^.!?\n]+[.!?]*/g) ?? []).filter((s) => /\p{L}|\d/u.test(s)).length);
  const bereit = $derived(art === "zeitgenau" ? !!vorschau : !!vorschau || !!text.trim());
  const uebersetzt = $derived(art === "zeitgenau" && ausgang !== sprache);
  const dauer = $derived.by(() => {
    if (art === "zeitgenau") return "";
    const s = Math.round(text.length / ZEICHEN_JE_SEKUNDE / tempo);
    if (!s || (vorschau && !vorschau.text)) return "";
    return s < 90 ? `rund ${s} s` : `rund ${Math.round(s / 60)} min`;
  });

  onMount(() => {
    void api.einstellungWert<string>("stimme_vorgabe").then((v) => { if (v) stimme = { art: "katalog", name: v }; }).catch(() => {});
    void api.einstellungWert<Format>("format").then((v) => { if (v) format = v; }).catch(() => {});
    void api.einstellungWert<string>("sprache").then((v) => { if (v) sprache = v; }).catch(() => {});
  });
  onDestroy(() => clearInterval(warteTakt));
  $effect(() => { if (geraet.mobil) navigation.titel = ARTEN[art].titel; });
  // eine neue Anfrage (Datei gewählt) lädt ihre Quelle; ohne Anfrage bleibt nur, was getippt ist
  $effect(() => {
    const a = anfrage;
    untrack(() => {
      if (vorschau) text = "";
      vorschau = null;
      ohneText = null;
      if (a) void vorschauLaden(a);
    });
  });
  telefonkopf(() => kopf);

  async function vorschauLaden(kennung: string) {
    try {
      const a = await anfrageHolen(kennung);
      let v: Quellvorschau;
      try {
        v = await api.quelle(a.knoten_id, kennung);
      } catch (f) {
        if (!(f as Error).message.includes("kein Transkript")) throw f;
        ohneText = a.knoten_id;
        return;
      }
      if (kennung !== anfrage) return;
      vorschau = v;
      ohneText = null;
      clearInterval(warteTakt);
      transkribiert = false;
      name = v.name.replace(/\.[^.]+$/, "");
      if (v.sprache) ausgang = v.sprache;
      if (v.text) text = v.text;
    } catch (f) {
      fehler = (f as Error).message;
    }
  }

  async function transkribierenLassen() {
    if (!ohneText || !anfrage) return;
    fehler = "";
    try {
      const kennung = anfrage;
      await api.transkribierenLassen(ohneText, ausgang, kennung);
      transkribiert = true;
      warteTakt = setInterval(() => void vorschauLaden(kennung), NACHSEHEN_MS);
    } catch (f) {
      fehler = (f as Error).message;
    }
  }

  async function anlegen() {
    legtAn = true;
    fehler = "";
    try {
      const p = await api.planAnlegen({
        art, name: name.trim(), stimme, stimmen: Object.fromEntries(namen.map((n) => [n, rollen[n] ?? stimme])), sprache,
        format: art === "zeitgenau" ? null : format, tempo: art === "zeitgenau" ? 1 : tempo, ausgangssprache: art === "zeitgenau" ? ausgang : null,
        ...(vorschau ? { quelle_id: vorschau.id, anfrage_id: anfrage } : { text }),
      });
      gehe(`vertonen/${p.id}${anfrage ? `/anfrage/${anfrage}` : ""}`);
    } catch (f) {
      fehler = (f as Error).message;
    } finally {
      legtAn = false;
    }
  }

  /** Andere Art, gleicher Text; zwischen Text und Aufnahme passt die gewählte Datei nicht mehr */
  function artWechseln(neu: Art) {
    if (neu === art) return;
    if (neu === "zeitgenau") gehe("vertonen/neu/zeitgenau/kellerwolke", true);
    else gehe(`vertonen/neu/${neu}${anfrage && art !== "zeitgenau" ? `/anfrage/${anfrage}` : ""}`, true);
  }
  const dateiWaehlen = () => gehe(`vertonen/neu/${art}/kellerwolke`);
  const zweck = $derived(dateizweck(art));
</script>

{#snippet artwahl()}<span class="wh-wahl">{#each Object.entries(ARTEN) as [a, info] (a)}<button class={{ an: art === a }} title={info.titel} aria-label={info.titel} aria-pressed={art === a} onclick={() => artWechseln(a as Art)}><i class="fa-solid {info.symbol}"></i>{#if !geraet.mobil || art === a}<span class="wh-wort">{info.titel}</span>{/if}</button>{/each}</span>{/snippet}
{#snippet weiter()}<button class="wh-taste haupt" disabled={legtAn || !bereit} onclick={anlegen}>Weiter{#if !geraet.mobil}<i class="fa-solid {legtAn ? 'fa-circle-notch fa-spin' : 'fa-chevron-right'}"></i>{/if}</button>{/snippet}
{#snippet rueck()}<button class="wh-taste quadrat" title="Zurück" aria-label="Zurück" onclick={() => zurueck("vertonen")}><i class="fa-solid fa-chevron-left"></i></button>{/snippet}
{#snippet datei(kurz: boolean)}<button class={["wh-taste", { quadrat: kurz }]} title="Datei aus der Kellerwolke" aria-label="Datei aus der Kellerwolke" onclick={dateiWaehlen}><i class="fa-solid fa-folder-open"></i>{#if !kurz}Datei{/if}</button>{/snippet}
{#snippet kopf(marken: Snippet)}
  <div class="wh-kopfzeile">{@render rueck()}{@render artwahl()}{@render marken()}{#if !kellerwolke}{@render weiter()}{/if}</div>
{/snippet}
{#snippet namensfeld()}<input class="wh-eingabe vt-namensfeld" bind:value={name} placeholder="Name" aria-label="Name der Vertonung" />{/snippet}

<div class={["vt-platz", { hoch: geraet.mobil && !geraet.quer, quer: geraet.quer }]}>
  {#if !geraet.mobil}
    <div class="vt-leiste">
      {@render rueck()}{@render artwahl()}
      {#if kellerwolke}{#each kette as k, i (k.id ?? "wurzel")}<button class="wh-taste still" onclick={() => gehe(k.id ? `vertonen/neu/${art}/kellerwolke/${k.id}` : `vertonen/neu/${art}/kellerwolke`)}>{i === 0 ? "Meine Dateien" : k.name}</button>{/each}
      {:else}{@render namensfeld()}<div class="vt-gruppe">{@render datei(false)}{@render weiter()}</div>{/if}
    </div>
  {/if}
  {#if kellerwolke}
    <div class="wh-blatt wh-dateien">{#key `${art}/${ordner}`}<Dateiwahl {zweck} {ordner} bind:kette />{/key}</div>
  {:else}
    <div class="vt-angaben wh-telefon-frei">
      <StimmFeld wahl={stimme} farbe={1} zweizeilig onwahl={(w) => (stimme = w)} />
      {#if art === "zeitgenau"}
        <Feld name="Aufnahme auf" wert={ausgang} optionen={SPRACHWAHL} farbe={2} zweizeilig onwahl={(s) => (ausgang = s)} />
        <Feld name="Sprechen auf" wert={sprache} optionen={SPRACHWAHL} farbe={3} zweizeilig onwahl={(s) => (sprache = s)} />
      {:else}
        <Feld name="Sprache" wert={sprache} optionen={SPRACHWAHL} farbe={2} zweizeilig onwahl={(s) => (sprache = s)} />
        <Feld name="Sprechtempo" wert={tempo} optionen={SPRECHTEMPI} farbe={3} zweizeilig onwahl={(t) => (tempo = t)} />
        <Feld name="Format" wert={format} optionen={FORMATE} farbe={4} zweizeilig onwahl={(f) => (format = f)} />
      {/if}
    </div>
    {#if namen.length}
      <div class="vt-angaben rollen">{#each namen as n, i (n)}<StimmFeld name={n} wahl={rollen[n] ?? stimme} farbe={(i % 6) + 1} zweizeilig={geraet.mobil} onwahl={(w) => (rollen = { ...rollen, [n]: w })} />{/each}</div>
    {/if}
    {#if fehler}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{fehler}</p>{/if}
    <div class="wh-blatt vt-schreiben">
      {#if art === "zeitgenau"}
        {#if ohneText}
          <p><b>{transkribiert ? "Das Transkript entsteht." : "Zu dieser Aufnahme fehlt das Transkript."}</b><br />{transkribiert ? "Sobald es neben der Aufnahme liegt, geht es hier weiter." : `Die Transkription kann es anlegen, gesprochen wird ${SPRACHEN[ausgang]}.`}</p>
          {#if transkribiert}<p class="wh-leise"><i class="fa-solid fa-circle-notch fa-spin"></i></p>{:else}<button class="wh-taste an" onclick={transkribierenLassen}><i class="fa-solid fa-closed-captioning"></i>Transkribieren</button>{/if}
        {:else if vorschau}
          <p><b>{vorschau.name}</b><br />{vorschau.textquelle ?? "Transkript"}</p>
          <p>Das Ergebnis kommt als WAV neben die Aufnahme, in ihrer Abtastrate und mit ihren Kanälen.</p>
          {#if uebersetzt}<p>Vor dem Sprechen wird aus dem {SPRACHEN[ausgang]}en ins {SPRACHEN[sprache]}e übersetzt: vollständig und knapp genug für die Zeitfenster. Das Original bleibt bei jedem Satz stehen.</p>{/if}
        {:else if anfrage}<p class="wh-leise">{fehler ? "" : "Lädt ..."}</p>
        {:else}<button class="wh-taste an" onclick={dateiWaehlen}><i class="fa-solid fa-folder-open"></i>Aufnahme wählen</button>{/if}
      {:else}
        <textarea bind:value={text} readonly={!!vorschau} aria-label="Text" placeholder={art === "dialog" ? "Mara: Hörst du das?\nJonas: Nur der Wind." : "Text zum Vorlesen"}></textarea>
      {/if}
    </div>
    <div class={["vt-fuss", { eng: geraet.mobil }]}>
      <b class="wh-zahl">{saetze} {saetze === 1 ? "Satz" : "Sätze"}</b>{#if namen.length}<span class="wh-leise">{namen.length} Rollen</span>{/if}{#if dauer}<span class="wh-leise">{dauer}</span>{/if}
      {#if vorschau && !geraet.mobil && art !== "zeitgenau"}<span class="wh-leise vt-quelle">{vorschau.pfad}</span>{/if}
      <span class="wh-luft"></span>
      {#if geraet.mobil}<div class="wh-telefon vt-fusstasten">{@render namensfeld()}{@render datei(true)}</div>{/if}
    </div>
  {/if}
  {#if geraet.quer}<div class="wh-querleiste">{@render rueck()}{#each Object.entries(ARTEN) as [a, info] (a)}<button class={["wh-taste quadrat", { an: art === a }]} title={info.titel} aria-label={info.titel} aria-pressed={art === a} onclick={() => artWechseln(a as Art)}><i class="fa-solid {info.symbol}"></i></button>{/each}{#if !kellerwolke}<button class="wh-taste haupt quadrat" title="Weiter" aria-label="Weiter" disabled={legtAn || !bereit} onclick={anlegen}><i class="fa-solid fa-chevron-right"></i></button>{/if}</div>{/if}
</div>
