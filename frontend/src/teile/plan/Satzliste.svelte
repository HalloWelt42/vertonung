<script lang="ts">
  // Das Textbuch: jeder Satz eine Zeile. Am Rechner Nummer (zeitgenau: Zeit), Rolle, Text, Stand, Dauer und Anhören; am
  // Telefon Fließtext mit der Rolle davor, ein Tipp wählt den Satz, seine Tasten stehen dann unten.
  import { marke, Mitrollen } from "appkern-oberflaeche";
  import type { Planwerk } from "../../lib/plan.svelte";
  import type { Abschnitt } from "../../lib/typen";
  import Satzstand from "./Satzstand.svelte";
  import Satztext from "./Satztext.svelte";

  let { werk, telefon = false }: { werk: Planwerk; telefon?: boolean } = $props();
  const jetzt = $derived(werk.einzeln ?? werk.jetzt);
  const mitRolle = $derived(werk.art !== "vorlesen");
  let blatt = $state<HTMLElement>();

  // Beim Abspielen läuft das Blatt mit, außer man rollt gerade selbst
  const mitrollen = new Mitrollen();
  $effect(() => {
    if (werk.spielt && werk.jetzt != null) mitrollen.folge(blatt?.querySelector(`[data-satz="${werk.jetzt}"]`));
  });

  const taste = (e: KeyboardEvent, tun: () => void) => { if (e.key === "Enter" && e.target === e.currentTarget) { e.preventDefault(); tun(); } };
  const aendern = (a: Abschnitt) => { if (!werk.wirdUebersetzt(a) && werk.bearbeitet !== a.nr) werk.bearbeitet = a.nr; };
</script>

<div role="group" aria-label="Sätze" class={["wh-blatt vt-saetze", werk.art, { telefon, mitoriginal: !!werk.plan?.ausgangssprache }]} bind:this={blatt} onwheel={mitrollen.selbstGerollt} ontouchmove={mitrollen.selbstGerollt}>
  {#each werk.saetze as a (a.nr)}
    {#if telefon}
      <div class={["vt-absatz", { jetzt: jetzt === a.nr, gewaehlt: werk.gewaehlt === a.nr }]} data-satz={a.nr} role="button" tabindex="0"
           onclick={() => { if (werk.bearbeitet !== a.nr) werk.gewaehlt = werk.gewaehlt === a.nr ? null : a.nr; }} onkeydown={(e) => taste(e, () => (werk.gewaehlt = a.nr))}>
        {#if mitRolle}<b class="vt-rolle" style:color={werk.farbe(a.rolle)}>{werk.rolle(a)}</b>{/if}
        <Satztext {werk} {a} /> <Satzstand {werk} {a} />
        {#if a.original && werk.mitOriginal && !werk.wirdUebersetzt(a)}<span class="vt-original" lang={werk.plan?.ausgangssprache ?? undefined}>{a.original}</span>{/if}
      </div>
    {:else}
      <div class={["vt-satz", { jetzt: jetzt === a.nr }]} data-satz={a.nr}>
        <span class="vt-nr" title={werk.zeitfenster(a) || undefined}>{werk.art === "zeitgenau" && a.start != null ? marke(a.start) : a.nr}</span>
        {#if mitRolle}<span class="vt-rolle" style:color={werk.farbe(a.rolle)} title={werk.rolle(a)}>{werk.rolle(a)}</span>{/if}
        <div class="vt-text" role="button" tabindex="0" title={werk.bearbeitet === a.nr ? undefined : "Klicken zum Ändern"} onclick={() => aendern(a)} onkeydown={(e) => taste(e, () => aendern(a))}><Satztext {werk} {a} /></div>
        {#if werk.plan?.ausgangssprache}<div class="vt-original" lang={werk.plan?.ausgangssprache ?? undefined}>{a.original && !werk.wirdUebersetzt(a) ? a.original : ""}</div>{/if}
        <div class="vt-staende"><Satzstand {werk} {a} /></div>
        <span class="vt-dauer">{werk.dauer(a)}</span>
        {#if werk.stand(a) === "offen"}<span></span>{:else}
          <button class="wh-taste quadrat still" title={werk.einzeln === a.nr ? "Stopp" : ["geaendert", "veraltet"].includes(werk.stand(a)) ? "Alte Fassung anhören" : "Satz anhören"}
                  aria-label={werk.einzeln === a.nr ? "Stopp" : `Satz ${a.nr} anhören`} onclick={() => werk.satzAnhoeren(a)}><i class="fa-solid {werk.einzeln === a.nr ? 'fa-stop' : 'fa-play'}"></i></button>{/if}
      </div>
    {/if}
  {:else}
    <p class="vt-leer">{werk.filter === "alle" ? "Kein Satz." : "Kein Satz mit dieser Auswahl."}</p>
  {/each}
</div>
