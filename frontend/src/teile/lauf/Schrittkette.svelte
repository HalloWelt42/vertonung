<script lang="ts">
  // Die fünf Schritte einer Vertonung; am Telefon nur Zeichen
  import type { Vertonung } from "../../lib/vertonungstypen";

  let { v, zaehler = "", telefon = false }: { v: Vertonung | null; zaehler?: string; telefon?: boolean } = $props();
  const SYMBOL: Record<string, string> = { transkript: "fa-file-lines", uebersetzen: "fa-language", sprechen: "fa-comment-dots", mischen: "fa-sliders", speichern: "fa-floppy-disk",
    transcript: "fa-file-lines", translate: "fa-language", speak: "fa-comment-dots", mix: "fa-sliders", save: "fa-floppy-disk" };
  const sprechen = (k: string) => k === "sprechen" || k === "speak";
</script>

<div class={["vz-schritte", { telefon }]}>
  {#each v?.lauf?.schritte ?? [] as s (s.kennung)}
    <span class={s.stand} title={s.titel}>{#if telefon}<i class="fa-solid {SYMBOL[s.kennung]}"></i>{:else}{#if s.stand !== "offen"}<i class="fa-solid {s.stand === 'fertig' ? 'fa-check' : 'fa-gear'}"></i>{/if}{s.titel}{#if s.stand === "laeuft"}<b class="wh-zahl">{sprechen(s.kennung) && zaehler ? zaehler : s.prozent != null ? `${s.prozent} %` : ""}</b>{/if}{/if}</span>
  {/each}
</div>
