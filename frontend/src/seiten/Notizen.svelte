<script lang="ts">
  // Notizen: links die Liste, rechts die gewählte Notiz oder die laufende Aufnahme; am Telefon eins nach dem anderen. Die
  // ausführlichen Ansichten (Bearbeiten, Kellerwolke, Sprecher, Wörterbuch) stehen als Unterseiten, siehe wege.ts.
  import { onMount, tick, type Snippet } from "svelte";
  import { aufnahmeAbschliessen, aufnahmenNachreichen, aufnahmeVerwerfen, Auswahl, beiRueckkehr, gehe, geraet, gespeicherteAufnahmen, HaltenTaste, navigation, Suchfeld, Tafel, uploadEntfernen, uploads, zurueck, type Gespeichert, type WahlSeite } from "appkern-oberflaeche";
  import * as api from "../lib/api";
  import { belegt, belegtFuer, mikrofonFuer } from "../lib/mikrofon.svelte";
  import { notizen } from "../lib/notizen.svelte";
  import type { Notiz } from "../lib/notiztypen";
  import { telefonkopf } from "../lib/telefonkopf.svelte";
  import Feld from "../teile/Feld.svelte";
  import AufnahmeBlatt from "../teile/notizen/AufnahmeBlatt.svelte";
  import Hoerwahl from "../teile/notizen/Hoerwahl.svelte";
  import { alsAuftrag, HOERANGABEN } from "../teile/notizen/hoerwahl";
  import NotizBlatt from "../teile/notizen/NotizBlatt.svelte";
  import NotizListe from "../teile/notizen/NotizListe.svelte";
  import * as tapi from "../transkription/lib/api";
  import { fortsetzung } from "../transkription/lib/fortsetzung.svelte";
  import { sprachOptionen } from "../transkription/lib/sprachen.svelte";
  import * as wege from "../transkription/lib/wege";
  import AufnahmeAnsicht from "../transkription/teile/AufnahmeAnsicht.svelte";
  import KellerwolkeQuelle from "../transkription/teile/KellerwolkeQuelle.svelte";
  import Sprecher from "../transkription/teile/Sprecher.svelte";
  import TranskriptAnsicht from "../transkription/teile/TranskriptAnsicht.svelte";
  import Woerterbuch from "../transkription/teile/Woerterbuch.svelte";

  const NACHREICHEN_MS = 30_000;
  const TEXTFILTER: [null | "ohne" | "mit", string][] = [[null, "Alle"], ["ohne", "Ohne Text"], ["mit", "Mit Text"]];
  let fehler = $state("");
  let meldung = $state("");
  let dateien = $state<HTMLInputElement>();
  let tafel = $state<"mehr" | "ordner" | null>(null);
  let neuerOrdner = $state("");
  let liegend = $state<Gespeichert[]>([]);
  let sendet = $state<string | null>(null);
  let holtNach = false;
  let auswahl = $state<string[] | null>(null);
  let hoerwahl = $state({ ...HOERANGABEN });
  let startet = $state(false);
  let zieht = $state(false);
  let sucht = $state(false);                 // Telefon: das Suchfeld steht im Kopf statt des Umschalters
  let sprechernamen = $state<string[]>([]);
  let kette = $state<WahlSeite["kette"]>([]);
  let suche = $state("");                    // in der Dateiwahl der Kellerwolke

  const ort = $derived(wege.ort());
  const nimmtAuf = $derived(belegtFuer("notiz"));
  const kennung = $derived(ort.unterseite ? null : ort.kennung);
  const gewaehlt = $derived(ort.aufnehmen ? null : kennung ?? (geraet.mobil ? null : notizen.eintraege[0]?.id ?? null));
  const viele = $derived(notizen.ordner.length > 4);
  const ohneOrdner = $derived(notizen.alle - notizen.ordner.reduce((a, o) => a + o.anzahl, 0));
  const ordnerfeld = $derived([{ wert: null as string | null, titel: `Alle ${notizen.alle}` }, ...notizen.ordner.map((o) => ({ wert: o.ordner as string | null, titel: `${o.ordner} ${o.anzahl}` })),
                               ...(notizen.ordner.length && ohneOrdner ? [{ wert: "" as string | null, titel: `Ohne Ordner ${ohneOrdner}` }] : [])]);
  const leererOrdner = $derived(notizen.ordner.find((o) => o.ordner === notizen.filter.ordner && !o.anzahl)?.ordner ?? null);

  onMount(() => {
    mikrofonFuer("notiz");
    void nachreichen();
    if (notizen.gesamt === null) void notizen.laden();         // eine Notiz direkt geöffnet: die Ordner fehlen noch
    const uhr = setInterval(() => void nachreichen(), NACHREICHEN_MS);
    const weg = [notizen.verfolgen(), beiRueckkehr(() => void nachreichen()), () => clearInterval(uhr)];
    return () => weg.forEach((f) => f());
  });
  $effect(() => { if (!nimmtAuf) void liegendeLaden(); });
  $effect(() => { if (!meldung) return; const uhr = setTimeout(() => (meldung = ""), 6000); return () => clearTimeout(uhr); });
  telefonkopf(() => (ort.unterseite ? kopfUnterseite : kopf));

  async function liegendeLaden() {
    if (!belegt() && mikrofonFuer("notiz")) liegend = await gespeicherteAufnahmen();
  }

  /** Was abgerissen oder ohne Netz liegen geblieben ist, kommt von selbst nach, auch das Verwerfen */
  async function nachreichen() {
    await liegendeLaden();
    if (belegt() || sendet || holtNach) return;
    holtNach = true;
    try {
      const da = await aufnahmenNachreichen();
      if (da.length) await notizen.laden();
      await liegendeLaden();
    } finally {
      holtNach = false;
    }
  }

  async function machen(arbeit: () => Promise<unknown>) {
    fehler = "";
    try {
      await arbeit();
    } catch (f) {
      fehler = (f as Error).message;
    }
  }

  function reiter(ziel: string) {
    tafel = null;
    fehler = "";
    gehe(ziel, true);
  }
  function oeffnen(n: Notiz) {
    if (auswahl) auswahl = auswahl.includes(n.id) ? auswahl.filter((x) => x !== n.id) : [...auswahl, n.id];
    else gehe(wege.notiz(n.id), !geraet.mobil);
  }

  function fertig(id: string) {
    if (ort.aufnehmen) gehe(wege.LISTE, true);          // "Zurück" führt von der neuen Notiz zur Liste
    gehe(wege.notiz(id), !geraet.mobil);
    notizen.geaendert(id);
  }

  function nichtAbgelegt(m: string) {
    fehler = `Hochladen ging nicht (${m}). Die Aufnahme liegt sicher auf diesem Gerät.`;
    gehe(wege.LISTE, true);
    void liegendeLaden();
  }

  const senden = (g: Gespeichert) => machen(async () => {
    sendet = g.id;
    try {
      const id = await aufnahmeAbschliessen(g.id);
      await liegendeLaden();
      if (id) fertig(id);
    } finally {
      sendet = null;
    }
  });
  const verwerfen = (g: Gespeichert) => machen(async () => { await aufnahmeVerwerfen(g.id); await liegendeLaden(); });

  const hochladen = (liste: File[]) => machen(async () => {
    if (!liste.length) return;
    let letzte = "";
    const nicht: string[] = [];
    for (const f of liste) {
      try {
        letzte = (await tapi.aufnahmeHochladen(f, f.name, notizen.filter.ordner ?? "")).id;
      } catch (e) {
        nicht.push(`${f.name}: ${(e as Error).message}`);
      }
      await notizen.laden();
    }
    if (letzte) fertig(letzte);
    if (nicht.length) throw new Error(nicht.join("; "));
  });

  const ordnerAnlegen = () => machen(async () => {
    if (!neuerOrdner.trim()) return;
    const { ordner } = await api.notizordnerAnlegen(neuerOrdner.trim());
    neuerOrdner = "";
    tafel = null;
    notizen.filtern({ ordner });
  });
  const ordnerLoeschen = (o: string) => machen(async () => { await api.notizordnerLoeschen(o); notizen.filtern({ ordner: null }); });

  const mehrereTranskribieren = () => machen(async () => {
    startet = true;
    try {
      const ids = notizen.eintraege.filter((n) => auswahl?.includes(n.id) && n.art !== "text");
      for (const n of ids) await tapi.transkribieren({ quelle_id: n.id, name: n.name, ...alsAuftrag(hoerwahl) });
      meldung = `${ids.length} ${ids.length === 1 ? "Notiz wird" : "Notizen werden"} transkribiert.`;
      auswahl = null;
      await notizen.laden();
    } finally {
      startet = false;
    }
  });

  function suchenBeginnen() {
    sucht = true;
    tafel = null;
    void tick().then(() => document.querySelector<HTMLInputElement>(".wh-kopfzeile .wh-suche input")?.focus());
  }
  function suchenEnde() {
    sucht = false;
    if (!notizen.suche) return;
    notizen.suche = "";
    notizen.suchen();
  }
  function mehr() {
    tafel = tafel === "mehr" ? null : "mehr";
    if (tafel && !sprechernamen.length) void tapi.sprecherNamen().then((n) => (sprechernamen = n)).catch(() => {});
  }
  const hinein = (ziel: string) => { tafel = null; gehe(ziel); };
  const hatDateien = (e: DragEvent) => !!e.dataTransfer?.types.includes("Files");
  const UNTERTITEL = { transkript: "Text", aufnahme: "Aufnahme", kellerwolke: "Kellerwolke", sprecher: "Sprecher", woerterbuch: "Wörterbuch" };
</script>

{#snippet suchen_()}<Suchfeld bind:wert={notizen.suche} klasse="wh-suche" placeholder="Suchen" aria-label="Notizen durchsuchen" oninput={() => notizen.suchen()} />{/snippet}
{#snippet mehrtaste()}<button class={["wh-taste quadrat", { an: tafel === "mehr" || notizen.gefiltert }]} data-tafeltaste title={notizen.gefiltert ? "Mehr, Filter aktiv" : "Mehr"} aria-label="Mehr" aria-expanded={tafel === "mehr"} onclick={mehr}><i class="fa-solid {notizen.gefiltert ? 'fa-filter' : 'fa-ellipsis-vertical'}"></i></button>{/snippet}
{#snippet umschalter()}<span class="wh-wahl tn-umschalter"><button class={{ an: ort.aufnehmen }} aria-pressed={ort.aufnehmen} onclick={() => reiter(wege.AUFNEHMEN)}>{#if nimmtAuf}<span class="tn-punkt"></span>{/if}Aufnehmen</button><button class={{ an: !ort.aufnehmen }} aria-pressed={!ort.aufnehmen} onclick={() => reiter(wege.LISTE)}>Notizen {notizen.alle || ""}</button></span>{/snippet}
{#snippet menuetaste()}<button class={["wh-taste quadrat", { an: notizen.menue }]} data-tafeltaste title="Mehr" aria-label="Mehr" aria-expanded={notizen.menue} onclick={() => (notizen.menue = !notizen.menue)}><i class="fa-solid fa-ellipsis-vertical"></i></button>{/snippet}
{#snippet rueck(ziel: string)}<button class="wh-taste quadrat still" title="Zurück" aria-label="Zurück" onclick={() => zurueck(ziel)}><i class="fa-solid fa-chevron-left"></i></button>{/snippet}
{#snippet kopf(marken: Snippet)}
  <div class="wh-kopfzeile">
    {#if ort.aufnehmen && nimmtAuf}{#if fortsetzung.ziel}<b class="tn-kopftitel">Weiter in {fortsetzung.ziel.name}</b>{:else}<button class="tn-kopfname tn-kopftitel" title="Name der Notiz" data-tafeltaste onclick={() => (notizen.menue = true)}>{notizen.neu.name || "Neue Notiz"}</button>{/if}{@render marken()}{@render menuetaste()}
    {:else if ort.aufnehmen}{@render umschalter()}{@render marken()}
    {:else if kennung}{@render rueck(wege.LISTE)}<button class="tn-kopfname" title="Umbenennen" onclick={() => (notizen.umbenennen = true)}>{navigation.titel || "Notiz"}</button>{@render marken()}{@render menuetaste()}
    {:else if sucht || notizen.suche}{@render suchen_()}{@render marken()}<button class="wh-taste quadrat" title="Suche schließen" aria-label="Suche schließen" onclick={suchenEnde}><i class="fa-solid fa-xmark"></i></button>
    {:else}{@render umschalter()}{@render marken()}<button class="wh-taste quadrat" title="Suchen" aria-label="Suchen" onclick={suchenBeginnen}><i class="fa-solid fa-magnifying-glass"></i></button>{@render mehrtaste()}{/if}
  </div>
{/snippet}
{#snippet kopfUnterseite(marken: Snippet)}<div class="wh-kopfzeile">{@render rueck(ort.unterseite === "transkript" && ort.kennung ? wege.notiz(ort.kennung) : wege.LISTE)}<b>{navigation.titel || UNTERTITEL[ort.unterseite ?? "transkript"]}</b>{@render marken()}</div>{/snippet}

{#snippet ordnerformular()}
  <form class="tn-ordnerneu" onsubmit={(e) => { e.preventDefault(); void ordnerAnlegen(); }}><input class="wh-eingabe" bind:value={neuerOrdner} placeholder="Neuer Ordner" aria-label="Name des neuen Ordners" /><button class="wh-taste quadrat" title="Anlegen" aria-label="Ordner anlegen" disabled={!neuerOrdner.trim()}><i class="fa-solid fa-check"></i></button></form>
{/snippet}
{#snippet mehrTafel()}
  <Tafel titel="Mehr" zeigen={false} klasse={geraet.mobil ? "vt-telefontafel" : "tn-tafel"} onschliessen={() => (tafel = null)}>
    {#if geraet.mobil}
      <Feld name="Ordner" wert={notizen.filter.ordner} optionen={ordnerfeld} farbe={1} zweizeilig onwahl={(o) => notizen.filtern({ ordner: o })} />
      <div class="wh-telefon">{@render ordnerformular()}</div>
    {/if}
    <span class="wh-wahl tn-textwahl">{#each TEXTFILTER as [w, titel] (titel)}<button class={{ an: notizen.filter.text === w }} aria-pressed={notizen.filter.text === w} onclick={() => notizen.filtern({ text: w })}>{titel}{w === "ohne" && notizen.ohneText ? ` ${notizen.ohneText}` : ""}</button>{/each}</span>
    <div class="vt-paar">
      <Feld name="Sprache" wert={notizen.filter.sprache} optionen={[{ wert: null, titel: "Alle" }, ...sprachOptionen(false)]} farbe={2} zweizeilig onwahl={(s) => notizen.filtern({ sprache: s })} />
      <Feld name="Sprecher" wert={notizen.filter.sprecher} optionen={[{ wert: null, titel: "Alle" }, ...sprechernamen.map((s) => ({ wert: s, titel: s }))]} farbe={3} zweizeilig onwahl={(s) => notizen.filtern({ sprecher: s })} />
    </div>
    <div class={["vt-stapel", { "wh-telefon": geraet.mobil }]}>
      <button class="wh-taste" onclick={() => { tafel = null; dateien?.click(); }}><i class="fa-solid fa-upload"></i>Hochladen</button>
      <button class="wh-taste" onclick={() => hinein(wege.KELLERWOLKE)}><i class="fa-solid fa-cloud"></i>Aus der Kellerwolke</button>
      <button class="wh-taste" onclick={() => { tafel = null; auswahl = []; }}><i class="fa-solid fa-list-check"></i>Mehrere transkribieren</button>
      <button class="wh-taste" onclick={() => hinein(wege.SPRECHER)}><i class="fa-solid fa-user-group"></i>Sprecher</button>
      <button class="wh-taste" onclick={() => hinein(wege.WOERTERBUCH)}><i class="fa-solid fa-book"></i>Wörterbuch</button>
      {#if leererOrdner}<HaltenTaste klasse="wh-taste" titel="Leeren Ordner {leererOrdner} löschen: 1 Sekunde halten" onausgeloest={() => { tafel = null; return ordnerLoeschen(leererOrdner!); }}><i class="fa-solid fa-folder-minus"></i>Ordner {leererOrdner} löschen</HaltenTaste>{/if}
    </div>
  </Tafel>
{/snippet}

<svelte:window ondragover={(e) => { if (!ort.unterseite && hatDateien(e)) { e.preventDefault(); zieht = true; } }} ondragleave={(e) => { if (!e.relatedTarget) zieht = false; }}
               ondrop={(e) => { if (!ort.unterseite && hatDateien(e)) { e.preventDefault(); zieht = false; void hochladen([...(e.dataTransfer?.files ?? [])]); } }} />
<input type="file" accept="audio/*,video/*" multiple hidden bind:this={dateien} onchange={(e) => { const f = [...(e.currentTarget.files ?? [])]; e.currentTarget.value = ""; void hochladen(f); }} />

{#if ort.unterseite}
  <div class={["tn-unterseite", { telefon: geraet.mobil }]}>
    {#if ort.unterseite === "transkript" && ort.kennung}{#key ort.kennung}<TranskriptAnsicht id={ort.kennung} beginn={ort.rest[0] && ort.rest[0] !== "anfrage" ? Number(ort.rest[0]) : null} anfrage={ort.anfrage} />{/key}
    {:else if ort.unterseite === "aufnahme" && ort.kennung}{#key ort.kennung}<AufnahmeAnsicht id={ort.kennung} anfrage={ort.anfrage} />{/key}
    {:else if ort.unterseite === "sprecher"}<Sprecher />
    {:else if ort.unterseite === "woerterbuch"}<Woerterbuch />
    {:else}
      {#if !geraet.mobil}
        <div class="vt-leiste">{@render rueck(wege.LISTE)}<h1>{kette.at(-1)?.name ?? "Kellerwolke"}</h1>{#if ort.kennung}<button class="wh-taste quadrat" title="Ordner höher" aria-label="Ordner höher" onclick={() => gehe(wege.ordnerDerKellerwolke(kette.length > 2 ? kette.at(-2)!.id : null))}><i class="fa-solid fa-arrow-turn-up"></i></button>{/if}<Suchfeld bind:wert={suche} klasse="wh-suche" placeholder="In diesem Ordner" aria-label="In diesem Ordner suchen" /></div>
      {/if}
      <div class={["wh-blatt wh-dateien", { telefon: geraet.mobil }]}>{#key ort.kennung}<KellerwolkeQuelle ordner={ort.kennung} {suche} bind:kette />{/key}</div>
    {/if}
  </div>
{:else}
  <div class={["vt-platz", { hoch: geraet.mobil && !geraet.quer, quer: geraet.quer }]}>
    {#if !geraet.mobil}
      <div class="vt-leiste">
        {@render umschalter()}
        {#if !ort.aufnehmen}
        {#if viele}<div class="wh-feld tn-ordnerfeld"><Auswahl wert={notizen.filter.ordner} optionen={ordnerfeld} titel="Ordner" onwahl={(o) => notizen.filtern({ ordner: o })} /></div>{:else}<span class="wh-wahl">{#each ordnerfeld as o (o.wert ?? "alle")}<button class={{ an: notizen.filter.ordner === o.wert }} aria-pressed={notizen.filter.ordner === o.wert} onclick={() => notizen.filtern({ ordner: o.wert })}>{o.titel}</button>{/each}</span>{/if}
        <span class="tn-anker"><button class={["wh-taste quadrat", { an: tafel === "ordner" }]} data-tafeltaste title="Ordner anlegen" aria-label="Ordner anlegen" aria-expanded={tafel === "ordner"} onclick={() => (tafel = tafel === "ordner" ? null : "ordner")}><i class="fa-solid fa-folder-plus"></i></button>
          {#if tafel === "ordner"}<Tafel titel="Neuer Ordner" zeigen={false} klasse="tn-tafel links" onschliessen={() => (tafel = null)}>{@render ordnerformular()}</Tafel>{/if}</span>
        {@render suchen_()}
        <div class="vt-gruppe"><span class="tn-anker">{@render mehrtaste()}{#if tafel === "mehr"}{@render mehrTafel()}{/if}</span></div>
        {/if}
      </div>
    {/if}
    <!-- schwebend: eine Meldung, die kommt oder geht, darf die Seite unter dem Finger nicht verschieben -->
    <div class={["tn-meldungen", { telefon: geraet.mobil }]}>
      {#if fehler || (notizen.fehler && !notizen.eintraege.length)}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{fehler || notizen.fehler}</p>{/if}
      {#if meldung}<p class="vt-meldung" role="status">{meldung}<button class="wh-taste quadrat still" title="Schließen" aria-label="Schließen" onclick={() => (meldung = "")}><i class="fa-solid fa-xmark"></i></button></p>{/if}
      {#each uploads.liste as u (u.id)}<p class={u.fehler ? "vt-fehler" : "vt-meldung"} role="status"><i class="fa-solid {u.fehler ? 'fa-triangle-exclamation' : 'fa-upload'}"></i>{u.name}: {u.fehler || (u.fertig ? "da" : `${u.groesse ? Math.round((u.gesendet / u.groesse) * 100) : 0} %`)}{#if u.fehler}<button class="wh-taste quadrat still" title="Schließen" aria-label="Schließen" onclick={() => uploadEntfernen(u.id)}><i class="fa-solid fa-xmark"></i></button>{/if}</p>{/each}
    </div>
    {#if ort.aufnehmen}<AufnahmeBlatt onfertig={fertig} onfehler={nichtAbgelegt} />
    {:else}<div class={["tn-zwei", { zieht }]}>
      {#if !geraet.mobil || !kennung}<NotizListe {gewaehlt} {auswahl} {liegend} {sendet} onoeffnen={oeffnen} onaufnahme={() => gehe(wege.AUFNEHMEN, !geraet.mobil)} onsenden={(g) => void senden(g)} onverwerfen={(g) => void verwerfen(g)} />{/if}
      {#if gewaehlt}<div class="tn-rechts">{#key gewaehlt}<NotizBlatt id={gewaehlt} />{/key}</div>
      {:else if !geraet.mobil}<div class="tn-rechts"><div class="wh-blatt tn-blatt"></div></div>{/if}
    </div>{/if}
    {#if auswahl}
      <div class={["tn-mehrere", { telefon: geraet.mobil }]}>
        <b>{auswahl.length} gewählt</b><Hoerwahl bind:wahl={hoerwahl} />
        <span class={["tn-tasten", { "wh-telefon": geraet.mobil }]}><button class="wh-taste" onclick={() => (auswahl = null)}>Abbrechen</button><button class="wh-taste haupt" disabled={!auswahl.length || startet} onclick={() => void mehrereTranskribieren()}><i class="fa-solid {startet ? 'fa-circle-notch fa-spin' : 'fa-closed-captioning'}"></i>Transkribieren</button></span>
      </div>
    {/if}
    {#if geraet.quer}<div class="wh-querleiste">{#if kennung}{@render rueck(wege.LISTE)}{@render menuetaste()}{:else if ort.aufnehmen}{#if nimmtAuf}{@render menuetaste()}{:else}<button class="wh-taste quadrat" title="Notizen" aria-label="Notizen" onclick={() => reiter(wege.LISTE)}><i class="fa-solid fa-list-ul"></i></button>{/if}{:else}<button class="wh-taste quadrat" title="Aufnehmen" aria-label="Aufnehmen" onclick={() => reiter(wege.AUFNEHMEN)}><i class="fa-solid fa-microphone"></i></button>{@render mehrtaste()}{/if}</div>{/if}
    {#if tafel === "mehr" && geraet.mobil}{@render mehrTafel()}{/if}
  </div>
{/if}
