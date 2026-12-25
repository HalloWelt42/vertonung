<script lang="ts">
  // Je Rolle ein Farbfeld mit ihrer Stimme; beim Vorlesen heißt die eine Rolle schlicht Stimme
  import type { Planwerk } from "../../lib/plan.svelte";
  import StimmFeld from "../StimmFeld.svelte";

  let { werk, zweizeilig = false }: { werk: Planwerk; zweizeilig?: boolean } = $props();
</script>

{#each werk.plan?.rollen ?? [] as r (r.kennung)}
  <StimmFeld name={werk.art === "vorlesen" ? "Stimme" : r.name} wahl={r.stimme} farbe={werk.farbnummer(r.kennung)} {zweizeilig} onwahl={(w) => werk.stimmeSetzen(r.kennung, w)} />
{/each}
