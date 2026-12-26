<script lang="ts">
  // Eine Notiz: Name, Ordner, Text zum Mitlesen, unten der Spieler. Weiter aufnehmen, vertonen, ausführlich bearbeiten,
  // kopieren, herunterladen, löschen. Ohne Text steht hier die Wahl zum Transkribieren, währenddessen der Stand.
  import { onDestroy, untrack } from "svelte";
  import { aufnahme, Auswahl, einzelton, farbe, gehe, geraet, HaltenTaste, inKellerwolke, kopieren, marke, Mitrollen, navigation, Spieler, Tafel } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { belegt } from "../../lib/mikrofon.svelte";
  import { notizen } from "../../lib/notizen.svelte";
  import type { Notiz } from "../../lib/notiztypen";
  import { schluessel, stimmOptionen } from "../../lib/stimmen.svelte";
  import { stimmgedaechtnis } from "../../lib/stimmgedaechtnis.svelte";
  import * as tapi from "../../transkription/lib/api";
  import { weiterAufnehmen } from "../../transkription/lib/fortsetzung.svelte";
  import { aktiverBeitrag } from "../../transkription/lib/mitlesen";
  import type { Aufnahme, ExportFormat, LoeschenWas, TranskriptAntwort } from "../../transkription/lib/typen";
  import * as wege from "../../transkription/lib/wege";
  import Mitlesen from "../../transkription/teile/Mitlesen.svelte";
  import Hoerwahl from "./Hoerwahl.svelte";
  import { alsAuftrag, HOERANGABEN } from "./hoerwahl";
  import StimmenFenster from "./StimmenFenster.svelte";

  let { id }: { id: string } = $props();

  const FORMATE: [ExportFormat, string][] = [["txt", "Text"], ["md", "Markdown"], ["docx", "Word"], ["srt", "Untertitel SRT"], ["vtt", "Untertitel VTT"], ["json", "JSON mit Zeiten"]];
  let notiz = $state<Notiz | null>(null);
  let text = $state<TranskriptAntwort | null>(null);
  let datei = $state<Aufnahme | null>(null);
  let welle = $state<number[] | null>(null);
  let fehler = $state("");
  let kopiert = $state(false);
  let tafel = $state<"stimme" | "laden" | "loeschen" | null>(null);
  let name = $state<string | null>(null);            // gerade umbenannt
  let zeit = $state(0);
  let laeuft = $state(false);
  let spieler = $state<Spieler>();
  let blatt = $state<HTMLElement>();
  let hoerwahl = $state({ ...HOERANGABEN });
  let startet = $state(false);
  const mitrollen = new Mitrollen();

  const segmente = $derived(text?.transkript.segmente ?? []);
  const sprecher = $derived(Object.fromEntries((text?.transkript.sprecher ?? []).map((s) => [s.kennung, s.name])));
  const mehrere = $derived(Object.keys(sprecher).length > 1);
  const jetzt = $derived(aktiverBeitrag(segmente, zeit));
  const begriff = $derived(notizen.suche.trim().toLowerCase());
  const ordnerwahl = $derived([{ wert: "", titel: "Ohne Ordner" }, ...notizen.ordner.map((o) => ({ wert: o.ordner, titel: o.ordner }))]);
  const stimme = $derived(stimmgedaechtnis.wahl);
  const stimmname = $derived(stimme ? stimmOptionen(stimme).find((o) => o.wert === schluessel(stimme))?.kurz ?? "Stimme" : "Stimme");
  const marken = $derived((text?.transkript.marker ?? datei?.marker ?? []).map((m) => ({ zeit: m.zeit, titel: m.titel })));
  const tonstand = $derived(datei?.geaendert_am ?? "");
  const spur = $derived(mehrere ? segmente.map((s) => ({ von: s.start, bis: s.ende, farbe: farbe(s.sprecher) })) : []);

  async function laden() {
    const eigene = id;                             // die Auswahl kann wechseln, während die Antwort unterwegs ist
    fehler = "";
    try {
      const n = await api.notiz(eigene);
      const transkript = n.transkript_id ?? (n.art === "text" ? n.id : null);
      const [t, a] = await Promise.all([transkript ? tapi.transkript(transkript) : null, n.art === "text" ? null : tapi.aufnahme(eigene)]);
      notiz = n;
      text = t;
      datei = a;
      if (geraet.mobil) navigation.titel = n.name;
      if (a) void tapi.wellenform(eigene).then((w) => (welle = w)).catch(() => {});
    } catch (f) {
      fehler = (f as Error).message;
    }
  }

  $effect(() => { void notizen.stand[id]; untrack(() => void laden()); });
  $effect(() => { if (notizen.umbenennen && notiz) { name = notiz.name; notizen.umbenennen = false; } });
  $effect(() => { if (jetzt >= 0 && laeuft) mitrollen.folge(blatt?.querySelector(`[data-nr="${jetzt}"]`)); });
  untrack(() => stimmgedaechtnis.laden());
  onDestroy(() => { clearTimeout(kopieruhr); notizen.menue = false; });

  async function machen(arbeit: () => Promise<unknown>) {
    fehler = "";
    try {
      await arbeit();
    } catch (f) {
      fehler = (f as Error).message;
    }
  }

  function umbenannt() {
    const neu = name?.trim();
    name = null;
    if (neu && notiz && neu !== notiz.name) void machen(async () => { notiz = await api.notizAendern(id, { name: neu }); notizen.geaendert(id); });
  }
  const verschieben = (ordner: string) => machen(async () => { notiz = await api.notizAendern(id, { ordner }); await notizen.laden(); });

  async function weiter() {
    if (!notiz) return;
    spieler?.anhalten();
    await weiterAufnehmen({ aufnahmeId: id, name: notiz.name, ab_s: notiz.dauer_s, transkript: !!text });
    if (aufnahme.laeuft) gehe(wege.AUFNEHMEN);
    else fehler = aufnahme.fehler;
  }

  let kopieruhr: ReturnType<typeof setTimeout>;
  const alsText = () => segmente.map((s, i) => (mehrere && s.sprecher !== segmente[i - 1]?.sprecher ? `${sprecher[s.sprecher ?? ""] ?? "Sprecher"}: ${s.text}` : s.text)).join("\n");
  async function kopierenJetzt() {
    kopiert = await kopieren(alsText());
    if (!kopiert) fehler = "Kopieren ging nicht.";
    clearTimeout(kopieruhr);
    kopieruhr = setTimeout(() => (kopiert = false), 1600);
  }

  const vertonen = () => machen(async () => {
    if (!stimme) return;
    startet = true;
    try {
      einzelton.anhalten();
      const p = await api.planAnlegen({ art: "vorlesen", name: notiz!.name, text: segmente.map((s) => s.text).join("\n"), stimme, tempo: stimmgedaechtnis.tempo,
                                        sprache: text!.transkript.sprache || null });
      await api.vertonen(p.id);
      gehe(`vertonen/${p.id}`);
    } finally {
      startet = false;
    }
  });

  const transkribieren = () => machen(async () => {
    startet = true;
    try {
      await tapi.transkribieren({ quelle_id: id, name: notiz!.name, ...alsAuftrag(hoerwahl) });
      notizen.geaendert(id);
    } finally {
      startet = false;
    }
  });

  const loeschen = (was: LoeschenWas) => machen(async () => {
    await tapi.inPapierkorb(was, notiz!.art === "text" ? null : id, text ? [text.id] : []);
    tafel = null;
    if (was === "transkript" && notiz!.art !== "text") notizen.geaendert(id);
    else {
      gehe(was === "aufnahme" && text ? wege.notiz(text.id) : wege.LISTE, true);
      await notizen.laden();
    }
  });
  const imMenue = (tun: () => unknown) => () => { notizen.menue = false; void tun(); };
  const bearbeiten = () => gehe(text ? wege.transkript(text.id) : wege.aufnahme(id));
  const zeigen = (t: typeof tafel) => (tafel = tafel === t ? null : t);
</script>

{#snippet haltetaste(was: LoeschenWas, titel: string, folge: string, symbol: string)}
  <HaltenTaste klasse="wh-taste tn-halten" titel="{titel}: 1 Sekunde halten" onausgeloest={() => loeschen(was)}><i class="fa-solid {symbol}"></i><span><b>{titel}</b><small>{folge}</small></span></HaltenTaste>
{/snippet}
{#snippet menueloeschen(was: LoeschenWas, titel: string, symbol: string)}
  <HaltenTaste titel="{titel}: 1 Sekunde halten. In der Kellerwolke lässt es sich zurückholen." onausgeloest={() => { notizen.menue = false; return loeschen(was); }}><i class="fa-solid {symbol}"></i>{titel}<small>1 s halten</small></HaltenTaste>
{/snippet}

<div class={["wh-blatt tn-blatt", { telefon: geraet.mobil }]}>
  {#if notiz}
    <div class={["tn-kopf", { "wh-telefon": geraet.mobil }]}>
      {#if name !== null}
        <!-- svelte-ignore a11y_autofocus -->
        <input class="tn-name" bind:value={name} autofocus aria-label="Name der Notiz" onblur={umbenannt} onkeydown={(k) => { if (k.key === "Enter") umbenannt(); else if (k.key === "Escape") name = null; }} />
      {:else if !geraet.mobil || geraet.quer}<h2><button title="Umbenennen: {notiz.name}" onclick={() => (name = notiz!.name)}>{notiz.name}</button></h2>{/if}
      {#if !geraet.mobil}<div class="wh-feld tn-ordnerfeld"><Auswahl wert={notiz.ordner} optionen={ordnerwahl} titel="Ordner" onwahl={(o) => void verschieben(o)} /></div>{/if}
      <div class="tn-kopftasten">
        {#if notiz.art === "ton"}<button class="wh-taste" title="Weiter aufnehmen, kommt hinten an diese Notiz" aria-label="Weiter aufnehmen" disabled={belegt() || !!notiz.auftrag} onclick={() => void weiter()}><i class="fa-solid fa-microphone"></i>Weiter</button>{/if}
        {#if segmente.length}
          <span class="tn-doppel">
            <button class="wh-taste" title="Vertonen mit {stimmname}" disabled={startet || !stimme} onclick={() => void vertonen()}><i class="fa-solid {startet ? 'fa-circle-notch fa-spin' : 'fa-volume-high'}"></i>Vertonen</button><button class={["wh-taste tn-stimmwahl", { an: tafel === "stimme" }]} data-tafeltaste title="Stimme wählen" aria-expanded={tafel === "stimme"} onclick={() => zeigen("stimme")}><span>{stimmname}</span><i class="fa-solid fa-chevron-down"></i></button>
            {#if tafel === "stimme"}<StimmenFenster beschaeftigt={startet} onvertonen={() => void vertonen()} onschliessen={() => (tafel = null)} />{/if}
          </span>
        {/if}
        {#if !geraet.mobil}
          <button class="wh-taste quadrat" title={text ? "Bearbeiten: Text, Sprecher, Fassungen" : "Marken bearbeiten"} aria-label="Bearbeiten" onclick={bearbeiten}><i class="fa-solid fa-pen"></i></button>
          {#if text}<button class="wh-taste quadrat" title={kopiert ? "Kopiert" : "Text kopieren"} aria-label={kopiert ? "Kopiert" : "Text kopieren"} onclick={() => void kopierenJetzt()}><i class="fa-solid {kopiert ? 'fa-check' : 'fa-copy'}"></i></button>{/if}
          <button class={["wh-taste quadrat", { an: tafel === "laden" }]} data-tafeltaste title="Herunterladen" aria-label="Herunterladen" aria-expanded={tafel === "laden"} onclick={() => zeigen("laden")}><i class="fa-solid fa-download"></i></button>
          <button class={["wh-taste quadrat", { an: tafel === "loeschen" }]} data-tafeltaste title="Löschen" aria-label="Löschen" aria-expanded={tafel === "loeschen"} onclick={() => zeigen("loeschen")}><i class="fa-solid fa-trash-can"></i></button>
        {/if}
        {#if tafel === "laden"}
          {#if geraet.mobil}<div class="tn-dunkel"></div>{/if}
          <Tafel titel="Herunterladen" klasse={geraet.mobil ? "tn-bogen" : "tn-tafel"} onschliessen={() => (tafel = null)}>
            <div class={["vt-stapel", { "wh-telefon": geraet.mobil }]}>
              {#if datei}<a class="wh-taste" href={tapi.aufnahmeAdresse(id)} download={datei.name}><i class="fa-solid fa-file-audio"></i>Aufnahme</a>{/if}
              {#if text}{#each FORMATE as [f, titel] (f)}<a class="wh-taste" href={tapi.exportAdresse(text.id, f)} download><i class="fa-solid fa-file-lines"></i>{titel}</a>{/each}{/if}
            </div>
          </Tafel>
        {:else if tafel === "loeschen"}
          <Tafel titel="In den Papierkorb" klasse="tn-tafel" onschliessen={() => (tafel = null)}>
            {#if notiz.verwendet.length}<p class="tn-warnung"><i class="fa-solid fa-link"></i>Verwendet in {notiz.verwendet.map((v) => `${v.app}: ${v.titel}`).join(", ")}</p>{/if}
            <div class="tn-halteliste">
              {#if text && notiz.art !== "text"}{@render haltetaste("ganz", "Notiz ganz", "Aufnahme und Text", "fa-trash-can")}{@render haltetaste("transkript", "Nur Text", "Die Aufnahme bleibt", "fa-file-lines")}{@render haltetaste("aufnahme", "Nur Aufnahme", "Der Text bleibt", "fa-microphone")}
              {:else}{@render haltetaste(text ? "transkript" : "ganz", "Notiz", text ? "Der Text" : "Die Aufnahme", "fa-trash-can")}{/if}
            </div>
            <p class="tn-hinweis">1 Sekunde halten. In der Kellerwolke lässt es sich zurückholen.</p>
          </Tafel>
        {/if}
      </div>
    </div>
  {/if}
  {#if fehler}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{fehler}</p>{/if}
  {#if notiz}
    {#if notiz.auftrag && notiz.auftrag.schritt !== undefined}
      <div class="tn-lauf">{#key notiz.auftrag.id}<Mitlesen auftrag={notiz.auftrag.id} onspringen={(t) => spieler?.springe(t, true)} />{/key}</div>
    {/if}
    {#if segmente.length}
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <div class="tn-text" bind:this={blatt} onwheel={mitrollen.selbstGerollt} ontouchmove={mitrollen.selbstGerollt}>
        {#each segmente as s, i (i)}
          <div class={["tn-satz", { jetzt: i === jetzt }]} data-nr={i}>
            {#if notiz.art === "text"}<span>{marke(s.start)}</span>{:else}<button title="Ab hier abspielen" aria-label="Ab {marke(s.start)} abspielen" onclick={() => { mitrollen.folgen(); spieler?.springe(s.start, true); }}>{marke(s.start)}</button>{/if}
            <div>{#if mehrere && s.sprecher !== segmente[i - 1]?.sprecher}<b style:color={farbe(s.sprecher)}>{sprecher[s.sprecher ?? ""] ?? "Sprecher"}</b>{/if}{#if begriff && s.text.toLowerCase().includes(begriff)}{@const k = s.text.toLowerCase().indexOf(begriff)}{s.text.slice(0, k)}<mark class="fund">{s.text.slice(k, k + begriff.length)}</mark>{s.text.slice(k + begriff.length)}{:else}{s.text}{/if}</div>
          </div>
        {/each}
      </div>
    {:else if !notiz.auftrag}
      <div class="tn-ohne">
        {#if text}<p class="wh-leise">Der Text ist leer.</p>{/if}
        <Hoerwahl bind:wahl={hoerwahl} />
        <button class="wh-taste an" disabled={startet} onclick={() => void transkribieren()}><i class="fa-solid {startet ? 'fa-circle-notch fa-spin' : 'fa-closed-captioning'}"></i>Transkribieren</button>
      </div>
    {:else}<span class="wh-luft"></span>{/if}
    {#if notiz.verwendet.length || marken.length || datei}
      <div class="tn-info">
        {#if notiz.verwendet.length}<span><i class="fa-solid fa-link"></i>Verwendet in {#each notiz.verwendet as v, i (v.app + v.kennung)}{i ? ", " : ""}{v.app}: {#if v.adresse}<a href={v.adresse}>{v.titel}</a>{:else}<b>{v.titel}</b>{/if}{/each}</span>{/if}
        {#each marken as m (m.zeit + m.titel)}<button title="Zur Marke {m.titel}" onclick={() => spieler?.springe(m.zeit, true)}><i class="fa-solid fa-bookmark"></i>{marke(m.zeit)}</button>{/each}
        {#if datei && inKellerwolke(datei.pfad)}<a class="tn-wolke" href={inKellerwolke(datei.pfad)} title={datei.pfad} aria-label="In der Kellerwolke zeigen"><i class="fa-solid fa-cloud"></i>{geraet.mobil ? "" : "Kellerwolke"}</a>{/if}
      </div>
    {/if}
  {:else if !fehler}<p class="vt-leer">Lädt ...</p>{/if}
</div>
{#if notiz && geraet.mobil && notizen.menue}
  <div class="tn-dunkel"></div>
  <Tafel titel="Notiz" zeigen={false} klasse="tn-bogen" onschliessen={() => (notizen.menue = false)}>
    <div class="wh-feld"><Auswahl wert={notiz.ordner} optionen={ordnerwahl} titel="Ordner" symbol="fa-folder" onwahl={(o) => void verschieben(o)} /></div>
    {#if notiz.verwendet.length}<p class="tn-warnung"><i class="fa-solid fa-link"></i>Verwendet in {notiz.verwendet.map((v) => `${v.app}: ${v.titel}`).join(", ")}</p>{/if}
    <div class="tn-menue">
      <button aria-label="Bearbeiten" onclick={imMenue(bearbeiten)}><i class="fa-solid fa-pen"></i>{text ? "Text bearbeiten" : "Marken bearbeiten"}</button>
      <button onclick={imMenue(() => (name = notiz!.name))}><i class="fa-solid fa-i-cursor"></i>Umbenennen</button>
      {#if text}<button onclick={() => void kopierenJetzt()}><i class="fa-solid {kopiert ? 'fa-check' : 'fa-copy'}"></i>{kopiert ? "Kopiert" : "Text kopieren"}</button>{/if}
      <button data-tafeltaste onclick={imMenue(() => (tafel = "laden"))}><i class="fa-solid fa-download"></i>Herunterladen</button>
      {#if text && notiz.art !== "text"}
        {@render menueloeschen("transkript", "Nur den Text löschen", "fa-file-lines")}{@render menueloeschen("aufnahme", "Nur die Aufnahme löschen", "fa-microphone")}
      {/if}
      {@render menueloeschen(notiz.art === "text" ? "transkript" : "ganz", "Löschen", "fa-trash-can")}
    </div>
  </Tafel>
{/if}
{#if notiz && notiz.art !== "text"}
  <div class={["tn-spieler", { telefon: geraet.mobil }]}><Spieler bind:this={spieler} src={tapi.aufnahmeTonAdresse(id) + (tonstand ? `?stand=${encodeURIComponent(tonstand)}` : "")} dauer={notiz.dauer_s ?? 0} wellenform={welle} {spur} marker={marken.map((m) => m.zeit)} bind:zeit bind:laeuft flach kompakt={geraet.mobil} /></div>
{/if}
