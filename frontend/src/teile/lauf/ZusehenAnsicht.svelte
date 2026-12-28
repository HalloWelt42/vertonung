<script lang="ts">
  // Zusehen, wie eine Vertonung entsteht (TV-26): links die Zeitachse, rechts Bild, Maß des Satzes und mitlaufender Text.
  // Am Telefon nur, was man auf einen Blick erfasst: Bild, Schritte, zwei Farbbänder und der Satz.
  import { onMount, untrack, type Snippet } from "svelte";
  import { gehe, geraet, marke, zurueck } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { telefonkopf } from "../../lib/telefonkopf.svelte";
  import { liste } from "../../lib/vertonungen.svelte";
  import { dort } from "../../lib/vertonungstypen";
  import { Zusehen } from "../../lib/zusehen.svelte";
  import Satzmass from "./Satzmass.svelte";
  import Schrittkette from "./Schrittkette.svelte";
  import Spuren from "./Spuren.svelte";

  let { id }: { id: string } = $props();
  const werk = untrack(() => new Zusehen(id));
  const v = $derived(werk.v);
  const z = $derived(werk.z);
  const satz = $derived(werk.satz);
  const video = $derived(v?.bild ? dort(v) : null);
  const farbe = (sprecher: number) => `var(--vz-s${((sprecher - 1) % 6) + 1})`;
  const prozent = $derived(v?.lauf?.fortschritt != null ? v.lauf.fortschritt * 100 : werk.laeuft ? 0 : 100);
  let film = $state<HTMLVideoElement>();
  let spielt = $state(false);
  let zeit = $state<number | null>(null);      // Stelle des Videos, sobald es lief
  let text = $state<HTMLElement>();
  const zeiger = $derived(zeit ?? (satz ? (satz.von + satz.bis) / 2 : 0));

  onMount(() => werk.verfolgen());
  // der gewählte Satz bleibt im Text im Blick; gerollt wird nur dieses Feld, nie die Seite
  $effect(() => {
    const zeile = satz && text?.querySelector<HTMLElement>(`[data-nr="${satz.nr}"]`);
    if (zeile && text) text.scrollTo({ top: zeile.offsetTop - text.clientHeight / 3, behavior: "smooth" });
  });
  function abspielen() {
    if (!film) return;
    if (!film.paused) return film.pause();
    if (zeit == null && satz) film.currentTime = satz.von;
    void film.play();
  }
  function mitlaufen() {
    if (!film || film.paused) return;
    zeit = film.currentTime;
    const jetzt = z?.saetze.find((s) => s.von <= zeit! && s.bis > zeit!);
    if (jetzt && jetzt.nr !== satz?.nr) werk.waehlen(jetzt);
  }
  function waehlen(nr: number) {
    const s = z?.saetze.find((x) => x.nr === nr);
    if (!s) return;
    werk.waehlen(s);
    if (film && zeit != null) { film.currentTime = s.von; zeit = s.von; }
  }
  async function abbrechen() { if (await liste.tun(() => api.laufAbbrechen(id))) gehe("vertonen", true); }
  telefonkopf(() => kopf);
</script>

{#snippet rueck(still: boolean)}<button class={["wh-taste quadrat", { still }]} title="Zurück" aria-label="Zurück" onclick={() => zurueck("vertonen")}><i class="fa-solid fa-chevron-left"></i></button>{/snippet}
{#snippet kopf(marken: Snippet)}<div class="wh-kopfzeile">{@render rueck(true)}<b>{v?.name ?? ""}</b>{@render marken()}</div>{/snippet}
{#snippet bild()}
  {#if video}<!-- svelte-ignore a11y_media_has_caption --><video bind:this={film} src={api.filmAdresse(video)} poster={api.bildAdresse(video)} preload="none" playsinline onplay={() => (spielt = true)} onpause={() => (spielt = false)} ontimeupdate={mitlaufen}></video>
    <button class="wh-taste haupt" title={spielt ? "Pause" : "Original abspielen"} aria-label={spielt ? "Pause" : "Original abspielen"} onclick={abspielen}><i class="fa-solid {spielt ? 'fa-pause' : 'fa-play'}"></i><span class="wh-zahl">{marke(zeiger)} / {marke(z?.dauer_s ?? v?.dauer_s ?? 0)}</span></button>{/if}
{/snippet}

<div class={["vt-platz vz", { hoch: geraet.mobil && !geraet.quer, quer: geraet.quer }]}>
  {#if !geraet.mobil}
    <div class="vt-leiste">{@render rueck(false)}<h1 title={v?.name}>{v?.name ?? ""}</h1><div class="vt-gruppe">
      {#if werk.laeuft}<Schrittkette {v} zaehler={z ? `${werk.gesprochen} von ${z.saetze.length}` : ""} />
        {#if werk.gewaehlt != null}<button class="wh-taste" title="Wieder dem zuletzt gesprochenen Satz folgen" onclick={() => { film?.pause(); zeit = null; werk.folgen(); }}><i class="fa-solid fa-location-crosshairs"></i>Folgen</button>{/if}
        <button class="wh-taste" onclick={abbrechen}><i class="fa-solid fa-xmark"></i>Abbrechen</button>{/if}</div></div>
  {/if}
  {#if werk.fehler}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{werk.fehler}</p>{/if}
  {#if geraet.mobil}
    <section class="vl-feld telefon"><div class="vz-schema">
      {#if video}<div class="vz-bild">{@render bild()}</div>{/if}
      {#if werk.laeuft}<Schrittkette {v} telefon />{/if}
      <span class="vl-balken dick"><i style:width="{prozent}%"></i></span>
      <div class="vz-band" title="Original">{#each z?.wechsel ?? [] as w, i (i)}<i style="left:{(w.von / z!.dauer_s) * 100}%; width:max(2px, calc({((w.bis - w.von) / z!.dauer_s) * 100}% - 1px)); background:{farbe(w.sprecher)}"></i>{/each}</div>
      <div class="vz-band" title="Gesprochen">{#each z?.saetze ?? [] as s (s.nr)}<i style="left:{(s.von / z!.dauer_s) * 100}%; width:max(2px, calc({((s.bis - s.von) / z!.dauer_s) * 100}% - 1px)); background:{s.nr === satz?.nr ? 'var(--wh-haupt)' : s.gesprochen ? farbe(s.sprecher) : 'var(--karte-3)'}"></i>{/each}</div>
      <p class="vz-mit" style:--f={satz ? farbe(satz.sprecher) : "var(--karte-3)"}><span>{satz?.text ?? (v ? v.lauf?.schritt || "Noch keine Zeitachse." : "Lädt ...")}</span></p>
    </div></section>
    {#if geraet.quer}<div class="wh-querleiste">{@render rueck(false)}</div>{/if}
  {:else}
    <div class="vl-zwei">
      <section class="vl-feld">{#if z}<Spuren {werk} {z} {zeiger} />{:else}<p class="vt-leer">{!v ? (werk.fehler ? "" : "Lädt ...") : werk.laeuft ? "Die Zeitachse beginnt, sobald der Text feststeht." : "Zu dieser Vertonung gibt es keine Zeitachse mehr."}</p>{/if}</section>
      <div class={["vz-rechts", { film: video }]}>
        {#if video}<section class="vl-feld vz-bild">{@render bild()}</section>{/if}
        <section class="vl-feld vz-masse">{#if satz}<Satzmass {satz} />{/if}</section>
        <section class="vl-feld"><div class="vl-rollen vz-text" bind:this={text}>{#each z?.saetze ?? [] as s (s.nr)}<button class={["vz-satz", { wahl: s.nr === satz?.nr, folgt: !s.gesprochen }]} data-nr={s.nr} style:--f={farbe(s.sprecher)} onclick={() => waehlen(s.nr)}><span class="vl-zahl vl-leise">{marke(s.von)}</span><span>{s.text}</span></button>{/each}</div></section>
      </div>
    </div>
  {/if}
</div>
