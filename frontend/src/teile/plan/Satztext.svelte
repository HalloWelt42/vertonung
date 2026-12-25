<script lang="ts">
  // Der Text eines Satzes oder, beim Ändern, sein Eingabefeld in derselben Schrift: nichts springt. Eingabe speichert,
  // Umschalt+Eingabe macht eine neue Zeile, Escape bricht ab, ein Klick daneben speichert.
  import type { Planwerk } from "../../lib/plan.svelte";
  import type { Abschnitt } from "../../lib/typen";

  let { werk, a }: { werk: Planwerk; a: Abschnitt } = $props();
  let entwurf = $state("");
  const hoehe = (feld: HTMLTextAreaElement) => { feld.style.height = "0"; feld.style.height = `${feld.scrollHeight}px`; };

  function beginnen(feld: HTMLTextAreaElement) {
    entwurf = feld.value = a.text;
    hoehe(feld);
    feld.focus();
    feld.setSelectionRange(feld.value.length, feld.value.length);
  }

  function tasten(e: KeyboardEvent) {
    if (e.key === "Escape") {
      e.stopPropagation();
      werk.bearbeitet = null;
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      werk.textSetzen(a.nr, entwurf);
    }
  }
</script>

{#if werk.bearbeitet === a.nr}
  <textarea class="vt-satzfeld" rows="1" aria-label="Satz {a.nr}" bind:value={entwurf} use:beginnen oninput={(e) => hoehe(e.currentTarget)}
            onkeydown={tasten} onblur={() => { if (werk.bearbeitet === a.nr) werk.textSetzen(a.nr, entwurf); }}></textarea>
{:else if werk.wirdUebersetzt(a)}<span class="wh-leise">{a.original ?? a.text}</span>
{:else}<span class={{ "vt-mark": werk.stand(a) === "geaendert" }}>{a.text}</span>{/if}
