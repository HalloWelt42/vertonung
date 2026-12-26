<script lang="ts">
  // Tonqualität: Format, Qualität, Kanäle und was der Browser am Ton richten darf
  import { aufnahme, TON_FORMATE, TON_STUFEN, verlustfrei } from "appkern-oberflaeche";
  import { tonwahl } from "../../lib/tonwahl";

  let { nurMono = false }: { nurMono?: boolean } = $props();
  const w = $derived(tonwahl.wahl);
  const ganz = $derived(verlustfrei(w.format));
  const kanaele = $derived(nurMono ? 1 : w.kanaele);
</script>

{#snippet schalter(titel: string, an: boolean, um: () => void)}
  <button class="tn-schaltzeile" role="switch" aria-checked={an} disabled={aufnahme.laeuft} onclick={um}><span>{titel}</span><i class={["tn-schalter", { an }]}></i></button>
{/snippet}

<div class="tn-angabe"><span>Format</span><span class="wh-wahl tn-textwahl">{#each TON_FORMATE as f (f.wert)}<button class={{ an: w.format === f.wert }} aria-pressed={w.format === f.wert} onclick={() => tonwahl.setzen({ format: f.wert })}>{f.titel}</button>{/each}</span></div>
<div class="tn-angabe"><span>Qualität</span>
  <span class="wh-wahl tn-textwahl">{#if ganz}<button class="an" disabled>Verlustfrei</button>{:else}{#each TON_STUFEN as s (s.wert)}<button class={{ an: w.stufe === s.wert }} aria-pressed={w.stufe === s.wert} onclick={() => tonwahl.setzen({ stufe: s.wert })}>{s.titel}</button>{/each}{/if}</span></div>
<div class="tn-angabe"><span>Kanäle</span>
  <span class="wh-wahl tn-textwahl"><button class={{ an: kanaele === 1 }} aria-pressed={kanaele === 1} onclick={() => tonwahl.setzen({ kanaele: 1 })}>Mono</button><button class={{ an: kanaele === 2 }} aria-pressed={kanaele === 2} disabled={nurMono} title={nurMono ? "Dieses Mikrofon liefert nur einen Kanal" : undefined} onclick={() => tonwahl.setzen({ kanaele: 2 })}>Stereo</button></span></div>
<div>{@render schalter("Rauschen mindern", w.rauschen, () => tonwahl.setzen({ rauschen: !w.rauschen }))}{@render schalter("Lautstärke ausgleichen", w.ausgleich, () => tonwahl.setzen({ ausgleich: !w.ausgleich }))}</div>
