<script lang="ts">
  // Wie ein Satz in seine Zeit passt: Länge des Originals, Platz, normale und eingepasste Länge im selben Maßstab
  import type { Zeitsatz } from "../../lib/vertonungstypen";

  let { satz }: { satz: Zeitsatz } = $props();
  const ist = $derived(satz.gesprochen ? satz.bis - satz.von : null);
  const balken = $derived([
    { name: "Original", s: satz.original_s, art: `s${(satz.sprecher - 1) % 6 + 1}` }, { name: "Platz", s: satz.platz_s, art: "raum" },
    { name: "Normal", s: satz.normal_s, art: "normal" }, { name: "Eingepasst", s: ist, art: "ist" }]);
  const laengster = $derived(Math.max(0.1, ...balken.map((b) => b.s ?? 0)));
  const zahl = (n: number, stellen: number) => n.toLocaleString("de-DE", { minimumFractionDigits: stellen, maximumFractionDigits: stellen });
</script>

<h3>Satz {satz.nr}: {#if !satz.gesprochen}noch nicht gesprochen{:else if satz.faktor > 1.005}<span class="wh-zahl">{zahl(satz.faktor, 2)}</span>-fach schneller{:else}normales Tempo{/if}</h3>
{#each balken as b (b.name)}
  <div class="vz-mass"><span>{b.name}</span><span class="vz-strecke"><i class={b.art} style:width="{((b.s ?? 0) / laengster) * 100}%"></i></span><span class="vl-zahl">{b.s == null ? (b.name === "Platz" && satz.gesprochen ? "frei" : "") : `${zahl(b.s, 1)} s`}</span></div>
{/each}
