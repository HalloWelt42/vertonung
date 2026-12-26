<script lang="ts">
  // Was die Aufnahme kostet und wie lange der Platz auf diesem Gerät reicht
  import { aufnahme, groesse, tonVerbrauch, type TonZiel } from "appkern-oberflaeche";
  import { hoechstens, spanne, tonwahl } from "../../lib/tonwahl";

  let { ziel }: { ziel: TonZiel } = $props();
  const verbrauch = $derived(tonVerbrauch(ziel));
</script>

<dl class="tn-werte">
  <dt>Verbrauch</dt><dd>{hoechstens(ziel)}{groesse(verbrauch * 60)} je Minute</dd>
  {#if aufnahme.laeuft}<dt>Belegt</dt><dd>{groesse(aufnahme.groesse)}</dd><dt>Gesichert</dt><dd>{aufnahme.gesichert === null ? "..." : aufnahme.gesichert ? "auf dem Server" : "nur auf diesem Gerät"}</dd>{:else}<dt>Eine Stunde</dt><dd>{hoechstens(ziel)}{groesse(verbrauch * 3600)}</dd>{/if}
  {#if tonwahl.frei !== null}<dt title="Freier Platz für diese App auf diesem Gerät">Frei</dt><dd>{groesse(tonwahl.frei)}</dd><dt>Reicht für</dt><dd>{spanne(tonwahl.frei / verbrauch)}</dd>{/if}
</dl>
