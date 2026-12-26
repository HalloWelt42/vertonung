<script lang="ts">
  // Stimme und Tempo zum Vertonen: alle Stimmen mit Suche und Bereichen, jede zum Anhören. Am Rechner klappt es unter der
  // Taste auf, am Telefon kommt es von unten.
  import { onMount, untrack } from "svelte";
  import { einzelton, geraet, Suchfeld, Tafel } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { alsWahl, schluessel, stimmenLaden, stimmenListe } from "../../lib/stimmen.svelte";
  import { stimmgedaechtnis } from "../../lib/stimmgedaechtnis.svelte";
  import type { StimmBereich } from "../../lib/typen";

  let { beschaeftigt = false, onvertonen, onschliessen }: { beschaeftigt?: boolean; onvertonen: () => void; onschliessen: () => void } = $props();

  const BEREICHE: [StimmBereich | "alle", string][] = [["alle", "Alle"], ["privat", "Privat"], ["fremd", "Fremd"], ["katalog", "Katalog"]];
  const TITEL: Record<StimmBereich, string> = { privat: "Privat", fremd: "Fremd", katalog: "Katalog" };
  const TEMPI = [0.8, 0.9, 1, 1.1, 1.2];
  let bereich = $state<StimmBereich | "alle">("alle");
  let suche = $state("");
  let liste = $state<HTMLElement>();

  interface Zeile { wert: string; name: string; bereich: StimmBereich; probe: string }
  const alle = $derived<Zeile[]>([
    ...(["privat", "fremd", "katalog"] as StimmBereich[]).flatMap((b) => stimmenListe[b].map((s) => (b === "katalog"
      ? { wert: `katalog:${s.name}`, name: s.name, bereich: b, probe: api.katalogprobeAdresse(s.name) }
      : { wert: `klon:${s.id}`, name: s.name, bereich: b, probe: api.probeAdresse(s.id) }))),
  ]);
  const begriff = $derived(suche.trim().toLowerCase());
  const sichtbar = $derived(alle.filter((z) => (bereich === "alle" || z.bereich === bereich) && z.name.toLowerCase().includes(begriff)));
  // Stand beim Öffnen: eine neue Wahl darf die Liste nicht unter dem Finger umordnen
  const vorher = untrack(() => [...stimmgedaechtnis.zuletzt]);
  const zuletzt = $derived(vorher.flatMap((s) => alle.find((z) => z.wert === s) ?? []));
  const mitZuletzt = $derived(bereich === "alle" && !begriff && zuletzt.length > 0);
  const tempo = $derived(stimmgedaechtnis.tempo);
  const gewaehlt = $derived(schluessel(stimmgedaechtnis.wahl));
  const fehler = $derived(bereich === "alle" ? "" : stimmenListe.fehler[bereich]);

  onMount(() => {
    void (stimmenListe.geladen ? Promise.resolve() : stimmenLaden()).then(() => setTimeout(() => liste?.querySelector(".an")?.scrollIntoView({ block: "nearest" })));
    return () => { if (einzelton.kennung?.startsWith("probe:")) einzelton.anhalten(); };
  });
</script>

{#snippet zeile(z: Zeile)}
  {@const spielt = einzelton.kennung === `probe:${z.wert}`}
  <div class={["tn-stimme", { an: gewaehlt === z.wert }]}>
    <button class="tn-hoeren" title={spielt ? "Stopp" : "Anhören"} aria-label={spielt ? "Stopp" : `${z.name} anhören`} onclick={() => einzelton.umschalten(`probe:${z.wert}`, z.probe)}><i class="fa-solid {spielt ? 'fa-stop' : 'fa-play'}"></i></button>
    <button class="tn-nehmen" aria-pressed={gewaehlt === z.wert} onclick={() => stimmgedaechtnis.nehmen(alsWahl(z.wert))}><b title={z.name}>{z.name}</b><small>{TITEL[z.bereich]}</small><i class="fa-solid fa-check" style:visibility={gewaehlt === z.wert ? "visible" : "hidden"}></i></button>
  </div>
{/snippet}

{#if geraet.mobil}<div class="tn-dunkel"></div>{/if}
<Tafel titel="Stimme wählen" zeigen={false} klasse={geraet.mobil ? "tn-stimmen telefon" : "tn-stimmen"} {onschliessen}>
  <Suchfeld bind:wert={suche} klasse="wh-suche tn-suche" placeholder="Stimme suchen" aria-label="Stimme suchen" />
  <span class="wh-wahl">{#each BEREICHE as [b, titel] (b)}<button class={{ an: bereich === b }} aria-pressed={bereich === b} onclick={() => (bereich = b)}>{titel}</button>{/each}</span>
  <div class="tn-stimmenliste" bind:this={liste}>
    {#if mitZuletzt}<h3 class="tn-gruppe">Zuletzt gewählt</h3>{#each zuletzt as z (z.wert)}{@render zeile(z)}{/each}<h3 class="tn-gruppe">Alle Stimmen</h3>{/if}
    {#each mitZuletzt ? sichtbar.filter((z) => !zuletzt.includes(z)) : sichtbar as z (z.wert)}{@render zeile(z)}
    {:else}<p class="vt-leer">{!stimmenListe.geladen ? "Lädt ..." : fehler || "Nichts gefunden."}</p>{/each}
  </div>
  <div class="tn-ende">
    <button class="wh-taste tn-tempo" title="Tempo" aria-label="Tempo {Math.round(tempo * 100)} %" onclick={() => stimmgedaechtnis.tempoSetzen(TEMPI[(TEMPI.indexOf(tempo) + 1) % TEMPI.length])}><i class="fa-solid fa-gauge"></i>{Math.round(tempo * 100)} %</button>
    <button class="wh-taste haupt" disabled={beschaeftigt || !gewaehlt} onclick={onvertonen}><i class="fa-solid {beschaeftigt ? 'fa-circle-notch fa-spin' : 'fa-volume-high'}"></i>Vertonen</button>
  </div>
</Tafel>
