// Einer Vertonung zusehen: ihr Stand und ihre Zeitachse, aufgefrischt, solange sie läuft. Der Ausschnitt folgt dem zuletzt
// gesprochenen Satz, bis man selbst einen wählt.
import { seitenFehler, takt } from "appkern-oberflaeche";
import * as api from "./api";
import type { Vertonung, Zeitachse, Zeitsatz } from "./vertonungstypen";

const TAKT_MS = 2000;
export const FENSTER_S = 30;
const VORLAUF_S = 8;

export class Zusehen {
  v = $state.raw<Vertonung | null>(null);
  z = $state.raw<Zeitachse | null>(null);
  fehler = $state("");
  gewaehlt = $state<number | null>(null);      // Nummer des Satzes, den man selbst gewählt hat
  #ab = $state<number | null>(null);           // selbst gewählter Ausschnitt

  constructor(readonly id: string) {}

  readonly laeuft = $derived(this.v?.zustand === "laeuft" || this.v?.zustand === "wartet");
  readonly gesprochen = $derived(this.z?.saetze.filter((s) => s.gesprochen).length ?? 0);
  readonly satz = $derived.by((): Zeitsatz | null => {
    const s = this.z?.saetze ?? [];
    return s.find((x) => x.nr === this.gewaehlt) ?? (this.laeuft ? s.filter((x) => x.gesprochen).at(-1) : undefined) ?? s[0] ?? null;
  });
  readonly ab = $derived(this.#begrenzt(this.#ab ?? (this.satz?.von ?? 0) - VORLAUF_S));

  waehlen(satz: Zeitsatz): void {
    this.gewaehlt = satz.nr;
    if (satz.von < this.ab || satz.bis > this.ab + FENSTER_S) this.#ab = this.#begrenzt(satz.von - VORLAUF_S / 2);
    else this.#ab = this.ab;
  }

  zeigen(mitte: number): void {
    this.#ab = this.#begrenzt(mitte - FENSTER_S / 2);
    const naechster = this.z?.saetze.find((s) => s.bis > this.#ab! + VORLAUF_S / 2);
    if (naechster) this.gewaehlt = naechster.nr;
  }

  /** wieder dem Lauf folgen */
  folgen(): void {
    this.gewaehlt = null;
    this.#ab = null;
  }

  verfolgen(): () => void {
    const t = takt(async () => {
      const warFertig = this.v !== null && !this.laeuft;
      if (warFertig && this.z) return;
      try {
        this.v = await api.vertonung(this.id);
        const neu = await api.zeitachse(this.id, this.z?.revision);
        if (neu && neu !== "gleich") this.z = neu;
        this.fehler = "";
      } catch (f) {
        if (!this.z) this.fehler = seitenFehler(f);
      }
    }, TAKT_MS);
    return () => t.stoppen();
  }

  #begrenzt(ab: number): number {
    return Math.max(0, Math.min((this.z?.dauer_s ?? 0) - FENSTER_S, ab));
  }
}
