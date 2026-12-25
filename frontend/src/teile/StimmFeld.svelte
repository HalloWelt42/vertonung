<script lang="ts">
  // Farbfeld zur Wahl einer Stimme (fremd, privat, Katalog): fürs Vorlesen oder für eine Rolle
  import { onMount } from "svelte";
  import { alsWahl, schluessel, stimmenLaden, stimmenListe, stimmOptionen } from "../lib/stimmen.svelte";
  import type { StimmWahl } from "../lib/typen";
  import Feld from "./Feld.svelte";

  let { name = "Stimme", wahl, farbe = 1, zweizeilig = false, onwahl }: {
    name?: string; wahl: StimmWahl; farbe?: number; zweizeilig?: boolean; onwahl: (w: StimmWahl) => void } = $props();

  onMount(() => { if (!stimmenListe.geladen) void stimmenLaden(); });
</script>

<Feld {name} wert={schluessel(wahl)} optionen={stimmOptionen(wahl)} {farbe} {zweizeilig} onwahl={(s) => onwahl(alsWahl(s))} />
