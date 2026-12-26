// Die Liste der Notizen: Ordner, Filter, Suche und Nachladen beim Rollen; sie lebt neben der Seite, damit nach einer Notiz
// alles steht wie vorher. Laufende Aufträge (Transkribieren, Fortsetzen) stehen an ihrer Notiz.
import { beiAuftrag, beiRueckkehr, type Auftrag } from "appkern-oberflaeche";
import * as api from "./api";
import type { Notiz, Notizfilter, NotizenSeite } from "./notiztypen";

const SCHRITT = 50;
const HOECHSTENS = 200;     // so viele gibt der Server auf einmal
const OFFEN: Notizfilter = { ordner: null, text: null, sprache: null, sprecher: null };

class Notizen {
  eintraege = $state<Notiz[]>([]);
  ordner = $state<NotizenSeite["ordner"]>([]);
  alle = $state(0);
  ohneText = $state(0);
  gesamt = $state<number | null>(null);
  filter = $state<Notizfilter>({ ...OFFEN });
  suche = $state("");
  laedt = $state(false);
  fehler = $state("");
  /** Name und Ordner der nächsten Notiz; ohne eigenen Ordner gilt der gefilterte */
  neu = $state({ name: "", ordner: null as string | null });
  /** die Taste mit den drei Punkten im Kopf des Telefons öffnet das Menü der Ansicht darunter */
  menue = $state(false);
  /** am Telefon steht der Name im Kopf der App: Antippen öffnet das Feld im Blatt */
  umbenennen = $state(false);
  /** zählt hoch, wenn sich an einer Notiz etwas geändert hat; das offene Blatt lädt dann nach */
  stand = $state<Record<string, number>>({});
  rollstelle = 0;
  #lauf = 0;                // nur die Antwort der jüngsten Anfrage zählt
  #takt: ReturnType<typeof setTimeout> | undefined;

  readonly gefiltert = $derived(!!(this.filter.text || this.filter.sprache || this.filter.sprecher));

  /** Lädt neu und behält so viele Zeilen, wie da waren; `vonVorn` beginnt wieder mit dem ersten Abschnitt */
  async laden(vonVorn = false): Promise<void> {
    const lauf = ++this.#lauf;
    const ziel = vonVorn ? SCHRITT : Math.max(SCHRITT, this.eintraege.length);
    this.laedt = true;
    try {
      const neu: Notiz[] = [];
      let seite: NotizenSeite;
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

  filtern(teil: Partial<Notizfilter>): void {
    this.filter = { ...this.filter, ...teil };
    void this.laden(true);
  }

  suchen(): void {
    clearTimeout(this.#takt);
    this.#takt = setTimeout(() => void this.laden(true), 250);
  }

  geaendert(id: string): void {
    this.stand[id] = (this.stand[id] ?? 0) + 1;
    void this.laden();
  }

  /** Folgt den Aufträgen an Aufnahmen, bis die zurückgegebene Funktion aufgerufen wird */
  verfolgen(): () => void {
    const weg = [beiAuftrag((a) => this.#auftrag(a)), beiRueckkehr(() => void this.laden())];
    return () => weg.forEach((f) => f());
  }

  #auftrag(a: Auftrag): void {
    if (!["transkribieren", "fortsetzen", "umwandeln"].includes(a.art)) return;
    const id = String(a.eingabe.aufnahme_id ?? a.eingabe.quelle_id ?? "");
    const e = this.eintraege.find((x) => x.id === id);
    if (a.zustand === "wartet" || a.zustand === "laeuft") {
      const neu = !e?.auftrag;
      if (e) e.auftrag = { id: a.id, zustand: a.zustand, fortschritt: a.fortschritt, schritt: a.schritt, phase: a.phase };
      if (neu) this.stand[id] = (this.stand[id] ?? 0) + 1;
    } else this.geaendert(id);
  }

  #holen(ab: number, anzahl: number): Promise<NotizenSeite> {
    return api.notizen({ ...this.filter, suche: this.suche.trim(), ab, anzahl });
  }

  #angaben(seite: NotizenSeite): void {
    this.gesamt = seite.gesamt;
    this.alle = seite.alle;
    this.ohneText = seite.ohne_text;
    this.ordner = seite.ordner;
    this.fehler = "";
  }
}

export const notizen = new Notizen();
