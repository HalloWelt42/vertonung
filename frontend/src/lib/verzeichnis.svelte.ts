// Die Liste aller Vertonungen: Filter, Suche und Nachladen beim Rollen. Sie lebt neben der Seite, damit nach einem Plan
// alles steht wie vorher (Filter, Suche, geladene Zeilen, Rollstelle).
import * as api from "./api";
import type { Art, Eintrag, Verzeichnis } from "./typen";

const SCHRITT = 50;
const HOECHSTENS = 200;     // so viele gibt der Server auf einmal

class Liste {
  eintraege = $state<Eintrag[]>([]);
  zahlen = $state<Verzeichnis["zahlen"]>({});
  gesamt = $state<number | null>(null);
  art = $state<Art | null>(null);
  suche = $state("");
  laedt = $state(false);
  fehler = $state("");
  rollstelle = 0;
  #lauf = 0;                // nur die Antwort der jüngsten Anfrage zählt
  #takt: ReturnType<typeof setTimeout> | undefined;

  readonly alle = $derived(Object.values(this.zahlen).reduce((a, b) => a + (b ?? 0), 0));

  /** Lädt neu und behält so viele Zeilen, wie da waren; `vonVorn` beginnt wieder mit dem ersten Abschnitt */
  async laden(vonVorn = false): Promise<void> {
    const lauf = ++this.#lauf;
    const ziel = vonVorn ? SCHRITT : Math.max(SCHRITT, this.eintraege.length);
    this.laedt = true;
    try {
      const neu: Eintrag[] = [];
      let seite: Verzeichnis;
      do {
        seite = await this.#holen(neu.length, Math.min(HOECHSTENS, ziel - neu.length));
        if (lauf !== this.#lauf) return;
        neu.push(...seite.eintraege);
      } while (neu.length < ziel && neu.length < seite.gesamt && seite.eintraege.length);
      this.eintraege = neu;
      this.#angaben(seite);
    } catch (f) {
      if (lauf === this.#lauf) this.fehler = (f as Error).message;
    } finally {
      if (lauf === this.#lauf) this.laedt = false;
    }
  }

  async mehr(): Promise<void> {
    if (this.laedt) return;
    const lauf = ++this.#lauf;
    this.laedt = true;
    try {
      const seite = await this.#holen(this.eintraege.length, SCHRITT);
      if (lauf !== this.#lauf) return;
      const da = new Set(this.eintraege.map((e) => e.id));      // inzwischen Neues verschiebt die Abschnitte
      this.eintraege.push(...seite.eintraege.filter((e) => !da.has(e.id)));
      this.#angaben(seite);
    } catch (f) {
      if (lauf === this.#lauf) this.fehler = (f as Error).message;
    } finally {
      if (lauf === this.#lauf) this.laedt = false;
    }
  }

  filtern(art: Art | null): void {
    this.art = art;
    void this.laden(true);
  }

  suchen(): void {
    clearTimeout(this.#takt);
    this.#takt = setTimeout(() => void this.laden(true), 250);
  }

  #holen(ab: number, anzahl: number): Promise<Verzeichnis> {
    return api.plaene({ art: this.art, suche: this.suche.trim(), ab, anzahl });
  }

  #angaben(seite: Verzeichnis): void {
    this.gesamt = seite.gesamt;
    this.zahlen = seite.zahlen;
    this.fehler = "";
  }
}

export const liste = new Liste();
