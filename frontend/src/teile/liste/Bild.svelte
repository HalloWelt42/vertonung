<script lang="ts">
  // Vorschaubild eines Videos; ohne Bild (eigene Vertonung, oder es lädt nicht) das Zeichen der Art
  import * as api from "../../lib/api";
  import { ARTEN } from "../../lib/typen";
  import { dort, type Vertonung } from "../../lib/vertonungstypen";

  let { v }: { v: Vertonung } = $props();
  let kaputt = $state(false);
</script>

{#if v.bild && !kaputt}<img class="vl-bild" src={api.bildAdresse(dort(v))} alt="" loading="lazy" onerror={() => (kaputt = true)} />
{:else}<span class="vl-bild"><i class="fa-solid {v.art === 'video' ? 'fa-film' : ARTEN[v.art].symbol}"></i></span>{/if}
