// Womit Notizen aufgenommen werden, je Gerät gemerkt, und wie die Zahlen dazu heißen
import { Tonwahl, TON_FORMATE, TON_STUFEN, verlustfrei, type TonZiel, type TonWahl } from "appkern-oberflaeche";

export const tonwahl = new Tonwahl("vertonung-notizen");

/** "MP3, Mono, Sprache"; bei WAV und FLAC gibt es keine Stufe */
export function tonname(w: TonWahl, kanaele: number = w.kanaele): string {
  const stufe = verlustfrei(w.format) ? "" : TON_STUFEN.find((s) => s.wert === w.stufe)?.titel;
  return [TON_FORMATE.find((f) => f.wert === w.format)?.titel, kanaele === 2 ? "Stereo" : "Mono", stufe].filter(Boolean).join(", ");
}

/** FLAC spart je nach Ton unterschiedlich viel, gerechnet ist die Obergrenze */
export const hoechstens = (z: Pick<TonZiel, "format">) => (z.format === "flac" ? "bis " : "");

/** "138 Std. 53 Min."; `kurz` lässt ab einer Stunde die Minuten weg */
export function spanne(sekunden: number, kurz = false): string {
  const minuten = Math.floor(sekunden / 60);
  const stunden = Math.floor(minuten / 60);
  if (!stunden) return `${minuten} Min.`;
  const h = `${stunden.toLocaleString("de-DE")} Std.`;
  return kurz ? h : `${h} ${minuten % 60} Min.`;
}
