<script lang="ts">
  // Vertonungen: die Liste und ihre Unterseiten. vertonen/eintrag/<kennung> (Angaben, am Rechner neben der Liste),
  // vertonen/zusehen/<kennung> (Zeitachse), vertonen/neu/<art>[/anfrage/<id>] (anlegen), vertonen/neu/<art>/kellerwolke
  // [/<ordner>] (Datei wählen) und vertonen/<plan>[/anfrage/<id>] (Sätze eines Plans).
  import { onMount } from "svelte";
  import { gehe, geraet, navigation, zurueck } from "appkern-oberflaeche";
  import { laufend, laufendeVerfolgen } from "../lib/laufend.svelte";
  import { ARTEN, type Art } from "../lib/typen";
  import ZusehenAnsicht from "../teile/lauf/ZusehenAnsicht.svelte";
  import Angaben from "../teile/liste/Angaben.svelte";
  import Liste from "../teile/liste/Liste.svelte";
  import Neu from "../teile/Neu.svelte";
  import PlanAnsicht from "../teile/plan/PlanAnsicht.svelte";

  const teile = $derived(navigation.seite === "stimmen" ? [] : navigation.teile);
  const neuArt = $derived(teile[0] === "neu" && teile[1] in ARTEN ? (teile[1] as Art) : null);
  const eintrag = $derived(teile[0] === "eintrag" ? teile[1] ?? null : null);
  const zusehen = $derived(teile[0] === "zusehen" ? teile[1] ?? null : null);
  const planId = $derived(teile[0] && !["neu", "eintrag", "zusehen"].includes(teile[0]) ? teile[0] : null);
  const anfrage = $derived(teile.includes("anfrage") ? teile[teile.indexOf("anfrage") + 1] ?? null : null);
  const kellerwolke = $derived(teile[2] === "kellerwolke");

  onMount(() => laufendeVerfolgen(() => {}));
</script>

{#if neuArt}
  <Neu art={neuArt} {anfrage} {kellerwolke} ordner={kellerwolke ? teile[3] ?? null : null} />
{:else if planId}
  {#key planId}<PlanAnsicht id={planId} {anfrage} laufend={laufend[planId] ?? null} />{/key}
{:else if zusehen}
  {#key zusehen}<ZusehenAnsicht id={zusehen} />{/key}
{:else if eintrag && geraet.mobil}
  <div class="vt-platz {geraet.quer ? 'quer' : 'hoch'}"><section class="vl-feld telefon">{#key eintrag}<Angaben id={eintrag} onweg={() => gehe("vertonen", true)} />{/key}</section>{#if geraet.quer}<div class="wh-querleiste"><button class="wh-taste quadrat" title="Zurück" aria-label="Zurück" onclick={() => zurueck("vertonen")}><i class="fa-solid fa-chevron-left"></i></button></div>{/if}</div>
{:else}
  <Liste offen={eintrag} />
{/if}
