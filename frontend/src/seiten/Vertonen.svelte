<script lang="ts">
  // Vertonungen: die Liste und ihre Unterseiten vertonen/neu/<art>[/anfrage/<id>] (anlegen), vertonen/neu/<art>/kellerwolke
  // [/<ordner>] (Datei wählen) und vertonen/<plan>[/anfrage/<id>] (Plan).
  import { onMount } from "svelte";
  import { navigation } from "appkern-oberflaeche";
  import { laufend, laufendeVerfolgen } from "../lib/laufend.svelte";
  import { ARTEN, type Art } from "../lib/typen";
  import { liste } from "../lib/verzeichnis.svelte";
  import Neu from "../teile/Neu.svelte";
  import PlanAnsicht from "../teile/plan/PlanAnsicht.svelte";
  import Verzeichnis from "../teile/Verzeichnis.svelte";

  const teile = $derived(navigation.seite === "stimmen" ? [] : navigation.teile);
  const neuArt = $derived(teile[0] === "neu" && teile[1] in ARTEN ? (teile[1] as Art) : null);
  const planId = $derived(teile[0] && teile[0] !== "neu" ? teile[0] : null);
  const anfrage = $derived(teile.includes("anfrage") ? teile[teile.indexOf("anfrage") + 1] ?? null : null);
  const kellerwolke = $derived(teile[2] === "kellerwolke");

  onMount(() => laufendeVerfolgen(() => { if (!planId && !neuArt) void liste.laden(); }));
</script>

{#if neuArt}
  <Neu art={neuArt} {anfrage} {kellerwolke} ordner={kellerwolke ? teile[3] ?? null : null} />
{:else if planId}
  {#key planId}<PlanAnsicht id={planId} {anfrage} laufend={laufend[planId] ?? null} />{/key}
{:else}
  <Verzeichnis />
{/if}
