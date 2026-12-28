<script lang="ts">
  // Die Zeitachse am Rechner: das ganze Stück als Übersicht, darunter 30 Sekunden mit einer Bahn je Spur
  import { marke } from "appkern-oberflaeche";
  import type { Zeitachse, Zeitsatz } from "../../lib/vertonungstypen";
  import { FENSTER_S, type Zusehen } from "../../lib/zusehen.svelte";
  import Welle, { type Kurve } from "./Welle.svelte";

  let { werk, z, zeiger }: { werk: Zusehen; z: Zeitachse; zeiger: number } = $props();
  const ab = $derived(werk.ab);
  const sekunden = $derived(Math.min(FENSTER_S, z.dauer_s));
  const ende = $derived(ab + sekunden);
  const imBild = (x: { von: number; bis: number }) => x.bis > ab && x.von < ende;
  const lage = (x: { von: number; bis: number }) => {
    const a = Math.max(x.von, ab), b = Math.min(x.bis, ende);
    return `left:${((a - ab) / sekunden) * 100}%; width:max(2px, calc(${((b - a) / sekunden) * 100}% - 2px))`;
  };
  const farbe = (sprecher: number) => `var(--vz-s${((sprecher - 1) % 6) + 1})`;
  const sprecher = $derived([...new Set(z.wechsel.map((w) => w.sprecher))].sort((a, b) => a - b));
  const reihe = (s: number) => `top:calc(${(sprecher.indexOf(s) / sprecher.length) * 100}% + 2px); height:calc(${100 / sprecher.length}% - 4px)`;
  const marken = $derived(Array.from({ length: Math.floor(sekunden / 5) + 1 }, (_, i) => i * 5));
  const gewaehlt = (s: Zeitsatz) => s.nr === werk.satz?.nr;
  const ergebnis = $derived<Kurve[]>(z.ergebnis ? [{ werte: z.ergebnis, farbe: "var(--vz-deutsch)" }] : [{ werte: z.hintergrund, farbe: "var(--vz-rest)", deckung: 0.9 }, { werte: z.deutsch, farbe: "var(--vz-deutsch)", deckung: 0.8 }]);

  function springen(e: PointerEvent & { currentTarget: HTMLElement }) {
    if (e.type === "pointermove" && e.buttons !== 1) return;
    const r = e.currentTarget.getBoundingClientRect();
    werk.zeigen(((e.clientX - r.left) / r.width) * z.dauer_s);
  }
  function tasten(e: KeyboardEvent) {
    if (e.key === "ArrowLeft") werk.zeigen(ab);
    else if (e.key === "ArrowRight") werk.zeigen(ende);
  }
</script>

{#snippet welle(kurven: Kurve[])}<Welle {kurven} von={ab} bis={ende} dauer={z.dauer_s} />{/snippet}
{#snippet bahn(name: string, zusatz: string, inhalt: import("svelte").Snippet)}
  <div class="vz-bahnzeile"><span><b>{name}</b><small>{zusatz}</small></span><div class="vz-bahn">{@render inhalt()}{#if zeiger >= ab && zeiger <= ende}<span class="vz-zeiger" style:left="{((zeiger - ab) / sekunden) * 100}%"></span>{/if}</div></div>
{/snippet}
{#snippet original()}{@render welle([{ werte: z.original, farbe: "var(--vz-deutsch)" }])}{/snippet}
{#snippet wechsel()}{#each z.wechsel.filter(imBild) as w, i (`${w.von}-${i}`)}<span class="vz-stueck" style="{lage(w)}; {reihe(w.sprecher)}; --f:{farbe(w.sprecher)}" title={w.text}>{w.bis - w.von > 1.2 ? w.text : ""}</span>{/each}{/snippet}
{#snippet hintergrund()}{@render welle([{ werte: z.hintergrund, farbe: "var(--vz-rest)" }])}{/snippet}
{#snippet deutsch()}{#each z.saetze.filter(imBild) as s (s.nr)}<button class={["vz-stueck", { folgt: !s.gesprochen, wahl: gewaehlt(s) }]} style="{lage(s)}; --f:{farbe(s.sprecher)}" title={s.text} onclick={() => werk.waehlen(s)}><span>{s.text}</span></button>{/each}{/snippet}
{#snippet fertig()}{@render welle(ergebnis)}{/snippet}

<div class="vz-spuren">
  <div class="vz-bahnzeile"><b>Ganze Länge</b>
    <div class="vz-bahn klick" role="slider" tabindex="0" aria-label="Ausschnitt" aria-valuemin="0" aria-valuemax={Math.round(z.dauer_s)} aria-valuenow={Math.round(ab)} aria-valuetext={marke(ab)} onpointerdown={springen} onpointermove={springen} onkeydown={tasten}>
      <Welle kurven={[{ werte: z.original, farbe: "var(--vz-deutsch)", deckung: 0.45 }, { werte: z.deutsch, farbe: "var(--akzent)" }]} von={0} bis={z.dauer_s} dauer={z.dauer_s} />
      <span class="vz-fenster" style="left:{(ab / z.dauer_s) * 100}%; width:max(4px, {(sekunden / z.dauer_s) * 100}%)"></span></div></div>
  <div class="vz-bahnzeile achse"><span></span><div class="vz-achse">{#each marken as m (m)}<span style:left="{(m / sekunden) * 100}%">{marke(ab + m)}</span>{/each}</div></div>
  {@render bahn("Original", "wie es ankommt", original)}
  {#if z.wechsel.length}{@render bahn("Sprecher", `${sprecher.length} erkannt`, wechsel)}{/if}
  {@render bahn("Hintergrund", z.hintergrund ? "Musik & Geräusche" : werk.laeuft ? "folgt" : "keiner", hintergrund)}
  {@render bahn("Gesprochen", werk.laeuft ? "schraffiert: folgt" : "neue Stimme", deutsch)}
  {@render bahn("Ergebnis", z.hintergrund ? "Stimme über Hintergrund" : "Stimme", fertig)}
</div>
