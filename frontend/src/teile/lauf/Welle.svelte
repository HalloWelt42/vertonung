<script lang="ts">
  // Hüllkurven eines Ausschnitts als eine Fläche je Kurve; `bis` blendet aus, was noch nicht da ist
  export interface Kurve { werte: number[] | null; farbe: string; deckung?: number }
  let { kurven, von, bis, dauer, spalten = 340 }: { kurven: Kurve[]; von: number; bis: number; dauer: number; spalten?: number } = $props();

  /** Je Spalte der höchste Wert ihres Stücks, gespiegelt um die Mitte */
  function flaeche(werte: number[]): string {
    const je = werte.length / dauer, breite = (bis - von) / spalten;
    let oben = "", unten = "";
    for (let k = 0; k < spalten; k++) {
      const a = Math.floor((von + k * breite) * je), b = Math.max(a + 1, Math.floor((von + (k + 1) * breite) * je));
      let m = 0;
      for (let i = a; i < b && i < werte.length; i++) if (werte[i] > m) m = werte[i];
      const h = Math.max(0.8, m * 0.47);
      oben += `L${k} ${(50 - h).toFixed(1)}L${k + 0.75} ${(50 - h).toFixed(1)}`;
      unten = `L${k + 0.75} ${(50 + h).toFixed(1)}L${k} ${(50 + h).toFixed(1)}${unten}`;
    }
    return `M0 50${oben}${unten}Z`;
  }
</script>

<svg viewBox="0 0 {spalten} 100" preserveAspectRatio="none" aria-hidden="true">
  {#each kurven as k, i (i)}{#if k.werte?.length}<path d={flaeche(k.werte)} style:fill={k.farbe} opacity={k.deckung ?? 1} />{/if}{/each}
</svg>
