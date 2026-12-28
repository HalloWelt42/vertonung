<script lang="ts">
  // Zustand einer Vertonung: läuft sie, der Schritt mit Balken, sonst Zeichen und Wort
  import { fertig, ZUSTAENDE, type Vertonung } from "../../lib/vertonungstypen";

  let { v, knapp = false }: { v: Vertonung; knapp?: boolean } = $props();
  const art = $derived(ZUSTAENDE.find((z) => z.wert === v.zustand)!);
  const jetzt = $derived(v.lauf?.schritte.find((s) => s.stand === "laeuft"));
  const prozent = $derived(v.lauf?.fortschritt != null ? Math.round(v.lauf.fortschritt * 100) : null);
</script>

{#if v.zustand === "laeuft"}
  <span class="vl-status laeuft" title={v.lauf?.schritt}>
    <span class="vl-schritt"><span>{jetzt?.titel ?? "Beginnt"}</span>{#if prozent != null}<span class="wh-zahl">{prozent} %</span>{/if}</span>
    {#if !knapp}<span class="vl-balken"><i style:width="{prozent ?? 0}%"></i></span>{/if}
  </span>
{:else if fertig(v) && v.offen}
  <span class="vl-status neu" title="So viele Sätze sind geändert, aber nicht neu gesprochen"><i class="fa-solid fa-pen"></i>{v.offen} geändert</span>
{:else}
  <span class="vl-status {v.zustand}" title={v.grund}><i class="fa-solid {art.symbol}"></i>{art.einzeln}</span>
{/if}
