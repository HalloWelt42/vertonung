// Eine Seite füllt den Kopf am Telefon hochkant selbst (Appkern, navigation.kopf). Jeder Ortswechsel leert ihn, auch das
// Umschreiben der Adresse: darum hängt das Setzen am Kopf selbst. Einmal je Seite beim Aufbau aufrufen.
import { onDestroy, type Snippet } from "svelte";
import { geraet, navigation } from "appkern-oberflaeche";

export function telefonkopf(kopf: () => Snippet<[Snippet]>): void {
  let gesetzt: Snippet<[Snippet]> | null = null;
  const wegnehmen = () => { if (gesetzt && navigation.kopf === gesetzt) navigation.kopf = null; };
  $effect(() => {
    if (geraet.mobil && !geraet.quer) {
      const neu = kopf();
      if (navigation.kopf !== neu) navigation.kopf = neu;
      gesetzt = neu;
    } else wegnehmen();
  });
  onDestroy(wegnehmen);
}
