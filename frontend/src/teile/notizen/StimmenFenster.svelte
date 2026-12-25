<script lang="ts">
  // Stimme und Tempo zum Vertonen: alle Stimmen mit Suche und Bereichen, jede zum Anhören. Am Rechner klappt es unter der
  // Taste auf, am Telefon kommt es von unten.
  import { onMount } from "svelte";
  import { einzelton, geraet, Suchfeld, Tafel } from "appkern-oberflaeche";
  import * as api from "../../lib/api";
  import { alsWahl, schluessel, stimmenLaden, stimmenListe, VORGABE } from "../../lib/stimmen.svelte";
  import type { StimmBereich, StimmWahl } from "../../lib/typen";

  let { wahl = $bindable(), tempo = $bindable(1), beschaeftigt = false, onvertonen, onschliessen }: {
    wahl: StimmWahl; tempo?: number; beschaeftigt?: boolean; onvertonen: () => void; onschliessen: () => void } = $props();

  const BEREICHE: [StimmBereich | "alle", string][] = [["alle", "Alle"], ["privat", "Privat"], ["fremd", "Fremd"], ["katalog", "Katalog"]];
  const TITEL: Record<StimmBereich, string> = { privat: "Privat", fremd: "Fremd", katalog: "Katalog" };
  const TEMPI = [0.8, 0.9, 1, 1.1, 1.2];
  let bereich = $state<StimmBereich | "alle">("alle");
  let suche = $state("");
  let liste = $state<HTMLElement>();

  interface Zeile { wert: string; name: string; bereich: StimmBereich; probe: string | null }
  const alle = $derived<Zeile[]>([
    { wert: "katalog:", name: VORGABE, bereich: "katalog", probe: null },
    ...(["privat", "fremd", "katalog"] as StimmBereich[]).flatMap((b) => stimmenListe[b].map((s) => (b === "katalog"
      ? { wert: `katalog:${s.name}`, name: s.name, bereich: b, probe: api.katalogprobeAdresse(s.name) }
      : { wert: `klon:${s.id}`, name: s.name, bereich: b, probe: api.probeAdresse(s.id) }))),
  ]);
  const begriff = $derived(suche.trim().toLowerCase());
  const sichtbar = $derived(alle.filter((z) => (bereich === "alle" || z.bereich === bereich) && z.name.toLowerCase().includes(begriff)));
  const gewaehlt = $derived(schluessel(wahl));
  const fehler = $derived(bereich === "alle" ? "" : stimmenListe.fehler[bereich]);

  onMount(() => {
    void (stimmenListe.geladen ? Promise.resolve() : stimmenLaden()).then(() => setTimeout(() => liste?.querySelector(".an")?.scrollIntoView({ block: "nearest" })));
    return () => { if (einzelton.kennung?.startsWith("probe:")) einzelton.anhalten(); };
  });
</script>

{#if geraet.mobil}<div class="tn-dunkel"></div>{/if}
<Tafel titel="Stimme wählen" zeigen={false} klasse={geraet.mobil ? "tn-stimmen telefon" : "tn-stimmen"} {onschliessen}>
  <Suchfeld bind:wert={suche} klasse="wh-suche tn-suche" placeholder="Stimme suchen" aria-label="Stimme suchen" />
  <span class="wh-wahl">{#each BEREICHE as [b, titel] (b)}<button class={{ an: bereich === b }} aria-pressed={bereich === b} onclick={() => (bereich = b)}>{titel}</button>{/each}</span>
  <div class="tn-stimmenliste" bind:this={liste}>
    {#each sichtbar as z (z.wert)}
      {@const spielt = einzelton.kennung === `probe:${z.wert}`}
      <div class={["tn-stimme", { an: gewaehlt === z.wert }]}>
        {#if z.probe}<button class="tn-hoeren" title={spielt ? "Stopp" : "Anhören"} aria-label={spielt ? "Stopp" : `${z.name} anhören`} onclick={() => einzelton.umschalten(`probe:${z.wert}`, z.probe!)}><i class="fa-solid {spielt ? 'fa-stop' : 'fa-play'}"></i></button>{:else}<span></span>{/if}
        <button class="tn-nehmen" aria-pressed={gewaehlt === z.wert} onclick={() => (wahl = alsWahl(z.wert))}><b title={z.name}>{z.name}</b><small>{z.wert === "katalog:" ? "" : TITEL[z.bereich]}</small><i class="fa-solid fa-check" style:visibility={gewaehlt === z.wert ? "visible" : "hidden"}></i></button>
      </div>
    {:else}<p class="vt-leer">{!stimmenListe.geladen ? "Lädt ..." : fehler || "Nichts gefunden."}</p>{/each}
  </div>
  <div class="tn-ende">
    <button class="wh-taste tn-tempo" title="Tempo" aria-label="Tempo {Math.round(tempo * 100)} %" onclick={() => (tempo = TEMPI[(TEMPI.indexOf(tempo) + 1) % TEMPI.length])}><i class="fa-solid fa-gauge"></i>{Math.round(tempo * 100)} %</button>
    <button class="wh-taste haupt" disabled={beschaeftigt} onclick={onvertonen}><i class="fa-solid {beschaeftigt ? 'fa-circle-notch fa-spin' : 'fa-volume-high'}"></i>Vertonen</button>
  </div>
</Tafel>
