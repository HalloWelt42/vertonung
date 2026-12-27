// Ein geöffneter Plan: laden, ändern (der Reihe nach, jede Änderung sofort sichtbar), sprechen, Sätze filtern, und wo die
// Wiedergabe gerade ist. Die Ansichten für Rechner und Telefon zeichnen nur.
import { einzelton, marke, navigation, type Auftrag } from "appkern-oberflaeche";
import * as api from "./api";
import { laufText } from "./laufend.svelte";
import type { Abschnitt, Plan, PlanAntwort, Rolle, Stand, StimmWahl } from "./typen";

export type Satzfilter = "alle" | "geaendert" | "veraltet" | "hinweis";
export const AELTER = "Unverändert, aber mit einer älteren Sprachausgabe gesprochen";
export interface Satzhinweis { text: string; titel?: string; ernst: boolean }

const AUSSPRACHE_HINWEIS = 0.15;      // wie im Server (modell/plan.py)
const GESTAUCHT_AB = 1.0001;
const GESCHOBEN_AB_S = 1.0;      // wie SPAETER_HINWEIS_S im Backend: weniger fällt nicht auf
const komma = (x: number, stellen: number) => x.toFixed(stellen).replace(".", ",");
export const prozent = (x: number) => `${Math.round(x * 100)} %`;
export const gestaucht = (a: Abschnitt) => (a.bericht?.stauchung ?? 1) > GESTAUCHT_AB;
export const geschoben = (a: Abschnitt) => (a.bericht?.versatz_s ?? 0) > GESCHOBEN_AB_S;

/** Was beim Sprechen eines Satzes auffiel, als kurze Wörter; `ernst`: hinhören lohnt sich */
export function hinweiseVon(a: Abschnitt): Satzhinweis[] {
  const b = a.bericht;
  if (!b) return [];
  const aus: Satzhinweis[] = [];
  if (geschoben(a)) aus.push({ text: `${komma(b.versatz_s, 1)} s später`, titel: "Geschoben, weil der Satz länger ist als sein Zeitfenster", ernst: true });
  if (b.ersatz) aus.push({ text: "Ersatzstimme", titel: "Die gewählte Stimme gelang nicht", ernst: true });
  if ((b.aussprache ?? 0) > AUSSPRACHE_HINWEIS) aus.push({ text: "Aussprache", titel: `Beim Zurückhören ${prozent(b.aussprache!)} abweichend: ${b.abweichungen.join(", ")}`, ernst: true });
  if (gestaucht(a)) aus.push({ text: `${komma(b.stauchung, 2)}-fach schneller`, titel: "Gestaucht, damit der Satz in sein Zeitfenster passt", ernst: false });
  if (b.weg === "luecke") aus.push({ text: "Lücke genutzt", titel: "Der Satz nutzt die Pause danach", ernst: false });
  if (b.versuche > 1) aus.push({ text: `${b.versuche}. Versuch`, titel: "Erst dieser Versuch gelang", ernst: false });
  return aus;
}

export class Planwerk {
  antwort = $state<PlanAntwort | null>(null);
  fehler = $state("");
  sendet = $state(false);
  filter = $state<Satzfilter>("alle");
  bearbeitet = $state<number | null>(null);
  /** am Telefon angetippter Satz: seine Tasten stehen unten statt des Spielers */
  gewaehlt = $state<number | null>(null);
  mitOriginal = $state(true);
  zeit = $state(0);
  spielt = $state(false);
  tempo = $state(1);
  readonly id: string;
  readonly anfrage: string | null;
  readonly #auftrag: () => Auftrag | null;
  #reihe: Promise<void> = Promise.resolve();
  #wartend = 0;            // Änderungen, die noch gespeichert werden
  #folge = 0;              // scheitert eine Änderung, verfallen die nach ihr angestellten

  constructor(id: string, anfrage: string | null, auftrag: () => Auftrag | null) {
    this.id = id;
    this.anfrage = anfrage;
    this.#auftrag = auftrag;
  }

  readonly plan = $derived(this.antwort?.plan ?? null);
  readonly art = $derived(this.plan?.art ?? null);
  readonly ergebnis = $derived(this.plan?.ergebnis ?? null);
  readonly rollen = $derived<Map<string, Rolle>>(new Map((this.plan?.rollen ?? []).map((r) => [r.kennung, r])));
  readonly #staende = $derived(new Map((this.antwort?.staende ?? []).map((s) => [s.nr, s])));
  readonly offen = $derived((this.antwort?.staende ?? []).filter((s) => s.stand !== "gesprochen").length);
  readonly veraltet = $derived((this.antwort?.staende ?? []).filter((s) => s.stand === "veraltet").length);
  /** vom Nutzer geändert oder noch nie gesprochen */
  readonly geaendert = $derived(this.offen - this.veraltet);
  readonly hinweise = $derived((this.antwort?.staende ?? []).filter((s) => s.hinweis).length);
  readonly saetze = $derived((this.plan?.abschnitte ?? []).filter((a) => {
    const s = this.#staende.get(a.nr);
    if (this.filter === "alle") return true;
    if (this.filter === "hinweis") return !!s?.hinweis;
    if (this.filter === "veraltet") return s?.stand === "veraltet";
    return s?.stand !== "gesprochen" && s?.stand !== "veraltet";
  }));
  /** von, bis und Farbe jedes Satzes im Ergebnis: für die Wellenform und die Stelle der Wiedergabe */
  readonly lage = $derived.by(() => {
    if (!this.ergebnis) return [];
    let t = 0;
    return (this.plan?.abschnitte ?? []).filter((a) => a.dauer_s != null).map((a) => {
      const von = this.art === "zeitgenau" ? (a.start ?? 0) + (a.bericht?.versatz_s ?? 0) : t;
      const bis = von + this.laenge(a);
      t = bis + a.pause_danach_s;
      return { nr: a.nr, von, bis, farbe: this.farbe(a.rolle) };
    });
  });
  /** der Satz, den das Ergebnis gerade spielt (oder an dem es angehalten steht) */
  readonly jetzt = $derived.by(() => {
    if (!this.spielt && !this.zeit) return null;
    let nr: number | null = null;
    for (const l of this.lage) {
      if (l.von > this.zeit + 0.05) break;
      nr = l.nr;
    }
    return nr;
  });
  /** der einzeln angehörte Satz */
  readonly einzeln = $derived.by(() => {
    const k = einzelton.kennung;
    return k?.startsWith(`abschnitt:${this.id}:`) ? Number(k.split(":")[2]) : null;
  });
  /** Taste zum Sprechen: null, wenn alles gesprochen ist; `kurz` steht am Telefon neben dem Symbol */
  readonly sprechtaste = $derived.by((): { text: string; kurz: string; laeuft: boolean } | null => {
    const a = this.#auftrag();
    if (a) return { text: laufText(a), kurz: laufText(a), laeuft: true };
    if (!this.plan || (this.ergebnis && !this.offen)) return null;
    return { text: this.ergebnis ? `${this.offen} neu sprechen` : "Sprechen", kurz: this.ergebnis ? String(this.offen) : "", laeuft: this.sendet };
  });

  stand = (a: Abschnitt): Stand => this.#staende.get(a.nr)?.stand ?? "offen";
  wirdUebersetzt = (a: Abschnitt): boolean => this.#staende.get(a.nr)?.uebersetzen ?? false;
  farbnummer = (kennung: string): number => ((Number(kennung.slice(1)) - 1) % 6) + 1;
  farbe = (kennung: string): string => `var(--s${this.farbnummer(kennung)})`;
  rolle = (a: Abschnitt): string => this.rollen.get(a.rolle)?.name ?? "";
  laenge = (a: Abschnitt): number => (a.dauer_s ?? (a.ende ?? 0) - (a.start ?? 0)) / (this.art === "zeitgenau" ? a.bericht?.stauchung ?? 1 : 1);
  dauer = (a: Abschnitt): string => (a.dauer_s != null ? `${komma(a.dauer_s, 1)} s` : "");
  zeitfenster = (a: Abschnitt): string => (a.start != null && a.ende != null ? `${marke(a.start)} bis ${marke(a.ende)}` : "");
  ergebnisAdresse = (): string => api.ergebnisAdresse(this.id, this.anfrage, `${this.ergebnis?.knoten_id}${this.ergebnis?.erstellt_am}`);

  async laden(): Promise<void> {
    this.fehler = "";
    try {
      this.antwort = await api.plan(this.id, this.anfrage);
      navigation.titel = this.antwort.plan.name;
    } catch (f) {
      this.fehler = (f as Error).message;
    }
  }

  /** Eine Änderung gilt sofort in der Ansicht und wird nach den früheren gespeichert; scheitert das, gilt der Server */
  #aendern(veraendern: (p: Plan) => void): void {
    if (!this.antwort) return;
    veraendern(this.antwort.plan);
    const neu = $state.snapshot(this.antwort.plan) as Plan;
    const folge = this.#folge;
    this.#wartend++;
    this.#reihe = this.#reihe.then(async () => {
      this.#wartend--;
      if (!this.antwort || folge !== this.#folge) return;
      this.fehler = "";
      try {
        const da = await api.planAendern(this.id, neu, this.antwort.stand, this.anfrage);
        // warten noch Änderungen, bleiben sie in der Ansicht stehen; nur der Stand rückt vor
        if (this.#wartend) Object.assign(this.antwort, { stand: da.stand, staende: da.staende });
        else this.antwort = da;
      } catch (f) {
        const meldung = (f as Error).message;
        this.#folge++;
        await this.laden();
        this.fehler = meldung;
      }
    });
  }

  stimmeSetzen(kennung: string, stimme: StimmWahl): void {
    this.#aendern((p) => { p.rollen.find((r) => r.kennung === kennung)!.stimme = stimme; });
  }

  tempoSetzen(tempo: number): void {
    this.#aendern((p) => { for (const r of p.rollen) r.tempo = tempo; });
  }

  formatSetzen(format: Plan["ziel"]["format"]): void {
    this.#aendern((p) => { p.ziel.format = format; });
  }

  textSetzen(nr: number, text: string): void {
    this.bearbeitet = null;
    const neu = text.trim();
    if (!neu || neu === this.plan?.abschnitte.find((a) => a.nr === nr)?.text) return;
    this.#aendern((p) => { p.abschnitte.find((a) => a.nr === nr)!.text = neu; });
  }

  async sprechen(): Promise<void> {
    this.sendet = true;
    this.fehler = "";
    try {
      await this.#reihe;             // erst speichern, was noch unterwegs ist
      await api.vertonen(this.id, this.anfrage);
    } catch (f) {
      this.fehler = (f as Error).message;
    } finally {
      this.sendet = false;
    }
  }

  satzAnhoeren(a: Abschnitt): void {
    einzelton.umschalten(`abschnitt:${this.id}:${a.nr}`, api.abschnittAdresse(this.id, a.nr, this.stand(a)));
  }
}
