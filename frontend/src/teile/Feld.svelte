<script lang="ts" generics="T extends string | number | null">
  // Farbfeld mit Auswahl: eine Angabe der Seite (Stimme, Tempo, Format, Sprache), die ganze Fläche ist die Taste
  import { Auswahl } from "appkern-oberflaeche";

  let { name, wert, optionen, farbe = 0, zweizeilig = false, onwahl }: {
    name: string; wert: T; optionen: { wert: T; titel: string; kurz?: string }[]; farbe?: number; zweizeilig?: boolean; onwahl: (w: T) => void } = $props();
</script>

<div class={["wh-feld", { zweizeilig }]} data-farbe={farbe || undefined}><Auswahl {wert} {optionen} vorsatz={name} titel={name} {onwahl} /></div>
