// Die Liste aller Vertonungen: Filter, Suche, Auswahl, Nachladen beim Rollen und was man mit ihnen tut. Sie lebt neben der
// Seite, damit nach einem Abstecher alles steht wie vorher. Solange die Seite offen ist, fragt sie nach (`verfolgen`).
import { SvelteSet } from "svelte/reactivity";
import { beiAuftrag, einzelton, seitenFehler, takt, toast } from "appkern-oberflaeche";
import * as api from "./api";
import { inArbeit, type QuelleStand, type Summe, type Vertonung, type VertonungenSeite, type Zustand } from "./vertonungstypen";

const SCHRITT = 60;
const HOECHSTENS = 500;       // so viele gibt der Server auf einmal
const TAKT_MS = 3000;
const RUHE_TAKTE = 5;         // läuft nichts, genügt jede fünfte Runde
const LEER: Summe = { anzahl: 0, groesse: 0 };

class Liste {
  eintraege = $state.raw<Vertonung[]>([]);
  summen = $state.raw<Partial<Record<Zustand, Summe>>>({});
  quellen = $state.raw<QuelleStand[]>([]);
  gesamt = $state<number | null>(null);
  zustand = $state<Zustand | null>(null);
  suche = $state("");
  gewaehlt = new SvelteSet<string>();
  waehlt = $state(false);      // Telefon: Tippen wählt aus
  laedt = $state(false);
  fehler = $state("");
  rollstelle = 0;
  #lauf = 0;                   // nur die Antwort der jüngsten Anfrage zählt
  #uhr: ReturnType<typeof setTimeout> | undefined;

  readonly alle = $derived(Object.values(this.summen).reduce((a, s) => ({ anzahl: a.anzahl + s.anzahl, groesse: a.groesse + s.groesse }), LEER));
  readonly auswahl = $derived(this.eintraege.filter((e) => this.gewaehlt.has(e.id)));
  /** Quellen, die sich anhalten lassen */
  readonly haltbar = $derived(this.quellen.filter((q) => q.angehalten !== null));
  readonly stoerung = $derived(this.quellen.filter((q) => !q.ok && q.meldung).map((q) => q.meldung).join("\n"));

  summe(z: Zustand | null): Summe {
    return z ? this.summen[z] ?? LEER : this.alle;
  }

  async laden(vonVorn = false): Promise<void> {
    const lauf = ++this.#lauf;
    const anzahl = Math.min(HOECHSTENS, vonVorn ? SCHRITT : Math.max(SCHRITT, this.eintraege.length));
    this.laedt = true;
    try {
      const seite = await this.#holen(0, anzahl);
      if (lauf !== this.#lauf) return;
      this.eintraege = seite.eintraege;
      this.#angaben(seite);
      const da = new Set(seite.eintraege.map((e) => e.id));
      for (const id of this.gewaehlt) if (!da.has(id)) this.gewaehlt.delete(id);     // nie etwas Unsichtbares gewählt lassen
    } catch (f) {
      if (lauf === this.#lauf) this.fehler = seitenFehler(f);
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
      this.eintraege = [...this.eintraege, ...seite.eintraege.filter((e) => !da.has(e.id))];
      this.#angaben(seite);
    } catch (f) {
      if (lauf === this.#lauf) this.fehler = seitenFehler(f);
    } finally {
      if (lauf === this.#lauf) this.laedt = false;
    }
  }

  filtern(zustand: Zustand | null): void {
    this.zustand = zustand;
    this.rollstelle = 0;
    void this.laden(true);
  }

  suchen(): void {
    clearTimeout(this.#uhr);
    this.#uhr = setTimeout(() => void this.laden(true), 250);
  }

  /** Fragt nach, bis die zurückgegebene Funktion aufgerufen wird: oft, solange etwas läuft, sonst selten */
  verfolgen(): () => void {
    let runde = 0;
    const t = takt(async () => {
      const arbeitet = this.eintraege.some(inArbeit);
      if (runde++ % (arbeitet ? 1 : RUHE_TAKTE) === 0 && !this.laedt) await this.laden();
    }, TAKT_MS);
    const ab = beiAuftrag((a) => { if (a.art === "vertonen" && a.zustand !== "laeuft") void this.laden(); });
    return () => { t.stoppen(); ab(); };
  }

  umschalten(id: string): void {
    if (!this.gewaehlt.delete(id)) this.gewaehlt.add(id);
  }

  alleWaehlen(): void {
    if (this.gewaehlt.size) this.gewaehlt.clear();
    else for (const e of this.eintraege) if (e.zustand !== "laeuft") this.gewaehlt.add(e.id);
  }

  auswahlAufheben(): void {
    this.gewaehlt.clear();
    this.waehlt = false;
  }

  // --- Handlungen: erst der Server, dann die Liste neu; ein Fehler steht kurz da ---------------------------------

  async tun(arbeit: () => Promise<unknown>): Promise<boolean> {
    try {
      await arbeit();
      return true;
    } catch (f) {
      const text = seitenFehler(f);
      if (text) toast(text, "warn");
      return false;
    } finally {
      await this.laden();
    }
  }

  erledigen = (ids: string[], erledigt = true) => this.tun(() => api.erledigen(ids, erledigt));

  /** Alle neuen, die zur Suche passen, auch die noch nicht geladenen */
  alleErledigen = () => this.tun(async () => api.erledigen(await this.#kennungen("neu"), true));

  loeschen = (ids: string[]) => this.tun(async () => {
    if (einzelton.kennung) einzelton.anhalten();
    const g = await api.vertonungenLoeschen(ids);
    if (g.misslungen.length) toast(g.misslungen.map((m) => `${m.name}: ${m.meldung}`).join("\n"), "warn");
  });

  resteLoeschen = async () => this.loeschen(await this.#kennungen("reste"));

  async #kennungen(zustand: Zustand): Promise<string[]> {
    const ids: string[] = [];
    let seite: VertonungenSeite;
    do {
      seite = await api.vertonungen({ zustand, suche: this.suche.trim(), ab: ids.length, anzahl: HOECHSTENS });
      ids.push(...seite.eintraege.map((e) => e.id));
    } while (seite.eintraege.length && ids.length < seite.gesamt);
    return ids;
  }

  anhalten = (angehalten: boolean) => this.tun(() => Promise.all(this.haltbar.map((q) => api.quelleAnhalten(q.kennung, angehalten))));

  #holen(ab: number, anzahl: number): Promise<VertonungenSeite> {
    return api.vertonungen({ zustand: this.zustand, suche: this.suche.trim(), ab, anzahl });
  }

  #angaben(seite: VertonungenSeite): void {
    this.gesamt = seite.gesamt;
    this.summen = seite.summen;
    this.quellen = seite.quellen;
    this.fehler = "";
  }
}

export const liste = new Liste();
