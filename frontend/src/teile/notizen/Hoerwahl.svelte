<script lang="ts">
  // Wie transkribiert wird: Hördienst, Sprache, Sprecher; vorbelegt aus den Einstellungen
  import { onMount } from "svelte";
  import { einstellungWert } from "../../lib/api";
  import { hoerdiensteLaden, hoerdienstOptionen, trenndiensteLaden, trenndienstOptionen, vorgabeHoerdienst, vorgabeTrenndienst } from "../../transkription/lib/hoerdienste.svelte";
  import { sprachOptionen } from "../../transkription/lib/sprachen.svelte";
  import { ANZAHL_OPTIONEN, SPRECHER_WEGE, type SprecherWeg } from "../../transkription/lib/sprecherwahl";
  import Feld from "../Feld.svelte";
  import type { Hoerangaben } from "./hoerwahl";

  let { wahl = $bindable() }: { wahl: Hoerangaben } = $props();

  onMount(async () => {
    const [sprache, sprecher] = await Promise.all([einstellungWert<string>("hoer_sprache"), einstellungWert<SprecherWeg>("sprecher_weg"),
                                                   hoerdiensteLaden(), trenndiensteLaden()]).catch(() => [null, null]);
    wahl = { ...wahl, sprache: sprache ?? wahl.sprache, sprecher: sprecher ?? wahl.sprecher, hoerdienst: vorgabeHoerdienst(), trenndienst: vorgabeTrenndienst() };
  });
</script>

<div class="tn-hoerwahl">
  <Feld name="Hördienst" wert={wahl.hoerdienst} optionen={hoerdienstOptionen()} farbe={1} zweizeilig onwahl={(w) => (wahl.hoerdienst = w)} />
  <Feld name="Sprache" wert={wahl.sprache} optionen={sprachOptionen()} farbe={2} zweizeilig onwahl={(w) => (wahl.sprache = w)} />
  <Feld name="Sprecher" wert={wahl.sprecher} optionen={SPRECHER_WEGE} farbe={3} zweizeilig onwahl={(w) => (wahl.sprecher = w)} />
  {#if wahl.sprecher === "trennung"}<Feld name="Sprecher aus" wert={wahl.trenndienst} optionen={trenndienstOptionen()} farbe={4} zweizeilig onwahl={(w) => (wahl.trenndienst = w)} />{/if}
  {#if wahl.sprecher !== "ohne"}<Feld name="Anzahl" wert={wahl.anzahl} optionen={ANZAHL_OPTIONEN} farbe={5} zweizeilig onwahl={(w) => (wahl.anzahl = w)} />{/if}
</div>
