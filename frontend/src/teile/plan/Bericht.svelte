<script lang="ts">
  // Was beim Sprechen herauskam: Zahlen, Zeitspuren (zeitgenau), Ergebnis und Quelle
  import { marke } from "appkern-oberflaeche";
  import { geschoben, gestaucht, prozent, type Planwerk } from "../../lib/plan.svelte";
  import Zeitspuren from "./Zeitspuren.svelte";

  let { werk }: { werk: Planwerk } = $props();
  const saetze = $derived(werk.plan?.abschnitte ?? []);
  const ersatz = $derived(saetze.filter((a) => a.bericht?.ersatz).length);
  const schnellste = $derived(Math.max(1, ...saetze.map((a) => a.bericht?.stauchung ?? 1)).toFixed(2).replace(".", ","));
  const aussprache = $derived(werk.plan?.aussprache ?? null);
  const name = (pfad: string) => pfad.split("/").at(-1) ?? pfad;
</script>

<dl class="vt-bericht">
  <dt>Gesprochen</dt><dd>{saetze.length - werk.geaendert} von {saetze.length}{werk.veraltet ? `, ${werk.veraltet} mit älterer Sprachausgabe` : ""}</dd>
  {#if werk.art === "zeitgenau"}
    {@const schneller = saetze.filter(gestaucht).length}
    <dt>Schneller</dt><dd>{schneller || "keiner"}{schneller ? `, höchstens ${schnellste}-fach` : ""}</dd>
    <dt>Später</dt><dd class={{ ernst: saetze.some(geschoben) }}>{saetze.filter(geschoben).length || "keiner"}</dd>
  {/if}
  <dt>Ersatzstimme</dt><dd class={{ ernst: ersatz > 0 }}>{ersatz || "keine"}</dd>
  {#if aussprache}
    <dt>Aussprache</dt><dd class={{ ernst: aussprache.auffaellig > 0 }} title="Beim Zurückhören abweichende Wörter, über alle geprüften Sätze nach Wörtern gewichtet">{aussprache.auffaellig || "keine"} auffällig, {prozent(aussprache.quote)} der Wörter abweichend</dd>
  {/if}
  <dt>Ergebnis</dt><dd title={werk.ergebnis?.pfad}>{werk.ergebnis ? `${name(werk.ergebnis.pfad)}, ${marke(werk.ergebnis.dauer_s)}` : "noch nicht gesprochen"}</dd>
  <dt>Quelle</dt><dd>{werk.antwort?.haupt_pfad}</dd>
</dl>
{#if werk.art === "zeitgenau"}<Zeitspuren {werk} />{/if}
