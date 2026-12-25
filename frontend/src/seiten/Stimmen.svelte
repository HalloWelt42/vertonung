<script lang="ts">
  // Stimmen: Privat, Fremd, Katalog als Liste, daneben die Angaben der gewählten (am Telefon eine eigene Ansicht). Die
  // Adresse sagt, was zu sehen ist: stimmen/<bereich>[/<stimme>]. Neu aus einer Datei oder mit dem Rekorder. Private
  // Stimmen gehören Menschen aus dem Umfeld: nur für erlaubte Apps, nie für Öffentliches.
  import { onMount, type Snippet } from "svelte";
  import { aufnahme, einzelton, gehe, geraet, navigation, Rekorder, Suchfeld, Tafel, zurueck, type NachDerAufnahme } from "appkern-oberflaeche";
  import * as api from "../lib/api";
  import { aufnehmenFuer, belegt, belegtFuer, mikrofonFuer } from "../lib/mikrofon.svelte";
  import { sekunden, SPRACHEN, type Stimme, type StimmBereich } from "../lib/typen";
  import { stimmenLaden, stimmenListe } from "../lib/stimmen.svelte";
  import { telefonkopf } from "../lib/telefonkopf.svelte";
  import StimmeAngaben from "../teile/StimmeAngaben.svelte";

  const BEREICHE: [StimmBereich, string, string][] = [["privat", "Privat", "fa-user-shield"], ["fremd", "Fremd", "fa-user-group"], ["katalog", "Katalog", "fa-book-open"]];
  let suche = $state("");
  let sucht = $state(false);                 // am Telefon steht das Suchfeld nur da, wenn man sucht
  let suchfeld = $state<HTMLInputElement | null>(null);
  let fehler = $state("");
  let meldung = $state("");
  let datei = $state<HTMLInputElement>();
  let neuOffen = $state(false);

  const teile = $derived(navigation.seite === "stimmen" ? navigation.teile : []);
  const bereich = $derived<StimmBereich>(BEREICHE.find(([b]) => b === teile[0])?.[0] ?? "fremd");
  const liste = $derived(stimmenListe[bereich]);
  const sichtbar = $derived(liste.filter((s) => s.name.toLowerCase().includes(suche.trim().toLowerCase())));
  const gewaehlt = $derived(liste.find((s) => s.id === teile[1]) ?? (geraet.mobil ? null : sichtbar[0] ?? null));
  const nimmtAuf = $derived(belegtFuer("probe"));
  const spielt = $derived(einzelton.kennung?.startsWith("probe:") ? einzelton.kennung.slice(6) : null);

  onMount(() => { mikrofonFuer("probe"); void stimmenLaden(); });
  $effect(() => { if (geraet.mobil && gewaehlt) navigation.titel = gewaehlt.name; });
  telefonkopf(() => kopf);

  const anhoeren = (s: Stimme) => einzelton.umschalten(`probe:${s.id}`, api.probeAdresse(s.id));
  const waehlen = (s: Stimme) => gehe(`stimmen/${s.bereich}/${s.id}`, !geraet.mobil);
  const zeigen = (b: StimmBereich) => gehe(`stimmen/${b}`, true);

  function suchen() {
    sucht = !sucht;
    if (sucht) setTimeout(() => suchfeld?.focus());
    else suche = "";
  }

  async function gespeichert(neu: Stimme) {
    meldung = neu.bereich !== bereich ? `${neu.name} liegt jetzt unter ${neu.bereich === "privat" ? "Privat" : "Fremd"}.` : "";
    await stimmenLaden();
    if (neu.bereich !== bereich) gehe(`stimmen/${neu.bereich}/${neu.id}`, true);
  }

  async function geloescht(s: Stimme) {
    meldung = `${s.name} liegt im Papierkorb der Kellerwolke.`;
    zeigen(bereich);
    await stimmenLaden();
  }

  async function hochladen(e: Event) {
    const feld = e.target as HTMLInputElement;
    const f = feld.files?.[0];
    feld.value = "";
    if (!f) return;
    fehler = "";
    const punkt = f.name.lastIndexOf(".");
    try {
      const neu = await api.stimmeHochladen(f, punkt > 0 ? f.name.slice(0, punkt) : f.name, bereich === "privat" ? "privat" : "fremd", punkt > 0 ? f.name.slice(punkt).toLowerCase() : ".wav");
      meldung = `${neu.name} angelegt, Probe ${sekunden(neu.dauer_s)}.`;
      await stimmenLaden();
      waehlen(neu);
    } catch (f2) {
      fehler = (f2 as Error).message;
    }
  }

  // Eine aufgenommene Probe wird gleich eine Stimme (privat: meist die eigene oder die von jemandem aus dem Umfeld)
  async function ablegen(fertig: { daten: Blob; info: { name: string } }): Promise<string> {
    const punkt = fertig.info.name.lastIndexOf(".");
    return (await api.stimmeHochladen(fertig.daten, fertig.info.name.slice(0, punkt), "privat", fertig.info.name.slice(punkt))).id;
  }

  async function zurStimme(d: NachDerAufnahme) {
    aufnahme.danach = null;
    await stimmenLaden();
    gehe(`stimmen/privat/${d.id}`, !geraet.mobil);
  }
</script>

{#snippet bereichswahl()}
  <span class="wh-wahl">{#each BEREICHE as [b, titel, symbol] (b)}<button class={{ an: bereich === b }} title={titel} aria-pressed={bereich === b} onclick={() => zeigen(b)}>{#if geraet.mobil}<i class="fa-solid {symbol}"></i>{/if}{#if !geraet.mobil || bereich === b}<span class="wh-wort">{titel}{#if stimmenListe.geladen}&nbsp;{stimmenListe[b].length}{/if}</span>{/if}</button>{/each}</span>
{/snippet}
{#snippet suchen_()}<Suchfeld bind:wert={suche} bind:feld={suchfeld} klasse="wh-suche" placeholder="Suchen" aria-label="Stimme suchen" />{/snippet}
{#snippet suchtaste()}<button class={["wh-taste quadrat", { an: sucht }]} title="Suchen" aria-label="Suchen" aria-pressed={sucht} onclick={suchen}><i class="fa-solid fa-magnifying-glass"></i></button>{/snippet}
{#snippet neutasten()}
  {#if bereich !== "katalog"}
    <button class="wh-taste" title={belegt() ? "Es läuft schon eine Aufnahme" : "Probe aufnehmen"} disabled={belegt()} onclick={() => { neuOffen = false; void aufnehmenFuer("probe"); }}><i class="fa-solid fa-microphone"></i>Aufnehmen</button>
    <button class="wh-taste" title="Probe hochladen" onclick={() => { neuOffen = false; datei?.click(); }}><i class="fa-solid fa-upload"></i>Hochladen</button>
  {/if}
{/snippet}
{#snippet neutaste()}{#if bereich !== "katalog"}<button class="wh-taste haupt quadrat" data-tafeltaste title="Neu" aria-label="Neu" aria-expanded={neuOffen} onclick={() => (neuOffen = !neuOffen)}><i class="fa-solid fa-plus"></i></button>{/if}{/snippet}
{#snippet rueck()}<button class="wh-taste quadrat still" title="Zurück" aria-label="Zurück" onclick={() => zurueck(`stimmen/${bereich}`)}><i class="fa-solid fa-chevron-left"></i></button>{/snippet}
{#snippet kopf(marken: Snippet)}
  <div class="wh-kopfzeile">
    {#if nimmtAuf}<b>Probe aufnehmen</b>{@render marken()}
    {:else if gewaehlt}{@render rueck()}<b>{gewaehlt.name}</b>{@render marken()}
    {:else}{#if sucht}{@render suchen_()}{:else}{@render bereichswahl()}{/if}{@render marken()}{@render suchtaste()}{@render neutaste()}{/if}
  </div>
{/snippet}

{#snippet zeile(s: Stimme)}
  <div class={["vt-stimme", { gewaehlt: !geraet.mobil && gewaehlt?.id === s.id }]} role="button" tabindex="0" onclick={() => waehlen(s)} onkeydown={(k) => k.key === "Enter" && k.target === k.currentTarget && waehlen(s)}>
    {#if s.bereich === "katalog"}<span class="vt-ohneprobe"><i class="fa-solid fa-user"></i></span>
    {:else}<button class="wh-taste quadrat still" title={spielt === s.id ? "Stopp" : "Probe anhören"} aria-label={spielt === s.id ? "Stopp" : `Probe von ${s.name} anhören`} onclick={(k) => { k.stopPropagation(); anhoeren(s); }}><i class="fa-solid {spielt === s.id ? 'fa-stop' : 'fa-play'}"></i></button>{/if}
    <span class="vt-name">{s.name}</span>
    <span class="vt-bekannt" title={s.angaben?.bekannt_als.join(", ")}>{s.angaben?.bekannt_als.join(", ") ?? ""}</span>
    <span class="vt-sprache">{SPRACHEN[s.angaben?.sprache ?? ""] ?? s.angaben?.sprache ?? ""}</span>
    <span class="vt-laenge">{sekunden(s.dauer_s)}</span>
  </div>
{/snippet}

<input type="file" accept="audio/*" hidden bind:this={datei} onchange={hochladen} />
<div class={["vt-platz", { hoch: geraet.mobil && !geraet.quer, quer: geraet.quer }]}>
  {#if nimmtAuf}
    <div class="wh-blatt vt-aufnahme">
      <Rekorder ort="Stimmen, Privat" {ablegen} onfertig={(m) => (meldung = m)}>
        {#snippet danach(d)}
          <p>Die Probe liegt als Stimme unter Privat. Dort lassen sich Name, Bereich und Referenztext ändern.</p>
          <button class="wh-taste an" onclick={() => void zurStimme(d)}><i class="fa-solid fa-user"></i>Zur Stimme</button>
        {/snippet}
      </Rekorder>
    </div>
  {:else}
    {#if !geraet.mobil}
      <div class="vt-leiste">{@render bereichswahl()}{@render suchen_()}<div class="vt-gruppe">{@render neutasten()}</div></div>
    {:else if geraet.quer && sucht && !gewaehlt}<div class="vt-suchzeile">{@render suchen_()}</div>{/if}
    {#if fehler || stimmenListe.fehler[bereich]}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{fehler || stimmenListe.fehler[bereich]}</p>{/if}
    {#if meldung}<p class="vt-meldung" role="status">{meldung}<button class="wh-taste quadrat still" title="Schließen" aria-label="Schließen" onclick={() => (meldung = "")}><i class="fa-solid fa-xmark"></i></button></p>{/if}
    <div class="vt-zwei">
      {#if !geraet.mobil || !gewaehlt}
        <div class={["wh-blatt vt-stimmen-liste", { telefon: geraet.mobil }]}>
          {#each sichtbar as s (s.id)}{@render zeile(s)}{:else}<p class="vt-leer">{!stimmenListe.geladen ? "Lädt ..." : suche ? "Nichts gefunden." : "Noch keine Stimme."}</p>{/each}
          {#if bereich === "privat"}<p class="vt-hinweis"><i class="fa-solid fa-shield-halved"></i>Nur für Apps, die du in den Einstellungen erlaubst, nie für Öffentliches.</p>{/if}
        </div>
      {/if}
      {#if gewaehlt}
        {#key gewaehlt.id}<StimmeAngaben stimme={gewaehlt} spielt={spielt === gewaehlt.id} onanhoeren={anhoeren} ongespeichert={gespeichert} ongeloescht={geloescht} />{/key}
      {:else if !geraet.mobil}<aside class="vt-karte"></aside>{/if}
    </div>
  {/if}
  {#if geraet.quer && !nimmtAuf}
    <div class="wh-querleiste">
      {#if gewaehlt}{@render rueck()}
      {:else}{@render neutaste()}{#each BEREICHE as [b, titel, symbol] (b)}<button class={["wh-taste quadrat", { an: bereich === b }]} title={titel} aria-label={titel} aria-pressed={bereich === b} onclick={() => zeigen(b)}><i class="fa-solid {symbol}"></i></button>{/each}{@render suchtaste()}{/if}
    </div>
  {/if}
  {#if neuOffen && geraet.mobil}<Tafel titel="Neu" zeigen={false} klasse="vt-telefontafel" onschliessen={() => (neuOffen = false)}><div class="wh-telefon vt-stapel">{@render neutasten()}</div></Tafel>{/if}
</div>
