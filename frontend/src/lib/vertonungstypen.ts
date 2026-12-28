// Eine Vertonung in der gemeinsamen Liste (wie app/vertonungen/modell.py) und ihre Zeitachse (app/zeitachse.py).
import type { Art } from "./typen";

export type Zustand = "laeuft" | "wartet" | "neu" | "reste" | "erledigt";

export interface Schritt { kennung: string; titel: string; stand: "fertig" | "laeuft" | "offen"; prozent: number | null }
export interface Lauf { fortschritt: number | null; schritt: string; schritte: Schritt[]; stimme: string }
export interface Tonspur {
  id: string; stimme: string; standard: boolean; hintergrund: boolean | null; version: string | null; groesse: number | null;
  dauer_s: number | null; datum: string | null;
}
export interface Vertonung {
  id: string; quelle: string; name: string; zusatz: string; art: Art | "video"; zustand: Zustand; datum: string | null; dauer_s: number | null;
  spuren: Tonspur[]; groesse: number; pfad: string; grund: string; lauf: Lauf | null; bild: boolean; seite: string;
  plan_id: string | null; anfrage_id: string | null; offen: number; hinweise: number;
}
export interface Summe { anzahl: number; groesse: number }
export interface QuelleStand { kennung: string; titel: string; ok: boolean; meldung: string; angehalten: boolean | null }
export interface VertonungenSeite { eintraege: Vertonung[]; gesamt: number; summen: Record<Zustand, Summe>; quellen: QuelleStand[] }
export interface Geaendert { ids: string[]; misslungen: { id: string; name: string; meldung: string }[] }
export type Untertitelwahl = "any" | "manual" | "never";
export interface NeuVertonen { stimme?: string | null; untertitel?: Untertitelwahl | null; hintergrund?: boolean | null }
export interface Vertonwahl { stimmen: string[]; stimme: string | null; untertitel: Untertitelwahl }

export interface Wechsel { von: number; bis: number; sprecher: number; text: string }
export interface Zeitsatz {
  nr: number; von: number; bis: number; sprecher: number; text: string; original: string | null; gesprochen: boolean;
  original_s: number | null; platz_s: number | null; normal_s: number | null; faktor: number;
}
export interface Zeitachse {
  revision: string; dauer_s: number; sprecher: number; original: number[] | null; hintergrund: number[] | null; deutsch: number[] | null;
  ergebnis: number[] | null; wechsel: Wechsel[]; saetze: Zeitsatz[];
}

export const ZUSTAENDE: { wert: Zustand; titel: string; einzeln: string; symbol: string }[] = [
  { wert: "laeuft", titel: "Läuft", einzeln: "Läuft", symbol: "fa-gear" },
  { wert: "wartet", titel: "Wartet", einzeln: "Wartet", symbol: "fa-hourglass-half" },
  { wert: "neu", titel: "Neu", einzeln: "Neu", symbol: "fa-bell" },
  { wert: "reste", titel: "Reste", einzeln: "Rest", symbol: "fa-broom" },
  { wert: "erledigt", titel: "Erledigt", einzeln: "Erledigt", symbol: "fa-check" }];
export const fertig = (v: Vertonung) => v.zustand === "neu" || v.zustand === "erledigt";
export const inArbeit = (v: Vertonung) => v.zustand === "laeuft" || v.zustand === "wartet";
export const spurenText = (n: number) => `${n} ${n === 1 ? "Spur" : "Spuren"}`;
/** Kennung bei ihrer Quelle, ohne deren Vorsatz */
export const dort = (v: Vertonung) => v.id.slice(v.id.indexOf(":") + 1);
