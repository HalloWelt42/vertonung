// Was sich aus einer Vertonung für ihre Tasten ergibt; Zeile, Fuß und Angaben sagen so dasselbe
import { groesse } from "appkern-oberflaeche";
import { spurenText, type Tonspur, type Vertonung } from "../../lib/vertonungstypen";

export const standardspur = (v: Vertonung): Tonspur | undefined => v.spuren.find((s) => s.standard) ?? v.spuren[0];
export const spielkennung = (v: Vertonung, s: Tonspur) => `spur:${v.id}:${s.id}`;

/** Was beim Löschen weggeht und was bleibt */
export function folgeDesLoeschens(alle: Vertonung[]): string {
  const spuren = alle.reduce((n, v) => n + (v.zustand === "wartet" ? 0 : v.spuren.length), 0);
  const bytes = alle.reduce((n, v) => n + (v.zustand === "wartet" ? 0 : v.groesse), 0);
  if (!spuren) return alle.every((v) => v.zustand === "wartet") ? "aus der Warteliste nehmen" : "Eintrag löschen";
  const bleibt = [...new Set(alle.map((v) => (v.art === "video" ? "das Video bleibt" : v.art === "zeitgenau" ? "die Aufnahme bleibt" : "")))].filter(Boolean);
  const pfade = [...new Set(alle.map((v) => v.pfad).filter(Boolean))].slice(0, 6);
  return [`${spurenText(spuren)} löschen (${groesse(bytes)})${bleibt.length ? `, ${bleibt.join(", ")}` : ""}`, ...pfade].join("\n");
}
