// Die zuletzt gewählte Stimme und ihr Tempo, auf dem Gerät gemerkt (HELF-714): jede Notiz und jede neue Vertonung beginnt
// damit. Ohne eigene Wahl gilt die eingestellte Stimme, dann die Zeit-Stimme, dann die erste eigene; nie die Vorgabe des
// Sprechdienstes. Eine Stimme, die es nicht mehr gibt, wird übersprungen.
import * as api from "./api";
import { alsWahl, schluessel, stimmenLaden, stimmenListe } from "./stimmen.svelte";
import type { StimmBereich, StimmWahl } from "./typen";

const MERKER = "vertonung_stimmwahl";
const HOECHSTENS = 3;                              // so viele stehen unter "Zuletzt gewählt"
const ZEIT_STIMME = /^zeit[\s-]*stimme$/i;

class Stimmgedaechtnis {
  zuletzt = $state<string[]>([]);
  tempo = $state(1);
  #eingestellt = $state("");
  #geladen = false;
  readonly wahl = $derived.by<StimmWahl | null>(() => {
    const s = this.zuletzt.find((z) => this.#da(z)) ?? this.#ausgang();
    return s ? alsWahl(s) : null;
  });

  constructor() {
    try {
      const g = JSON.parse(localStorage.getItem(MERKER) ?? "null") as { zuletzt?: unknown; tempo?: unknown } | null;
      if (Array.isArray(g?.zuletzt)) this.zuletzt = g.zuletzt.filter((s): s is string => typeof s === "string" && /^(klon|katalog):./.test(s));
      if (typeof g?.tempo === "number" && g.tempo >= 0.5 && g.tempo <= 2) this.tempo = g.tempo;
    } catch {
      // ohne Speicher beginnt es mit der eigenen Stimme
    }
  }

  /** Beim Öffnen einer Seite, die eine Stimme braucht */
  laden(): void {
    if (!stimmenListe.geladen) void stimmenLaden();
    if (this.#geladen) return;
    this.#geladen = true;
    void api.einstellungWert<string>("stimme_vorgabe").then((s) => (this.#eingestellt = s ?? "")).catch(() => (this.#geladen = false));
  }

  nehmen(w: StimmWahl): void {
    const s = schluessel(w);
    if (!s || s === "katalog:") return;
    this.zuletzt = [s, ...this.zuletzt.filter((z) => z !== s)].slice(0, HOECHSTENS);
    this.#merken();
  }

  tempoSetzen(t: number): void {
    this.tempo = t;
    this.#merken();
  }

  #merken(): void {
    try {
      localStorage.setItem(MERKER, JSON.stringify({ zuletzt: this.zuletzt, tempo: this.tempo }));
    } catch {
      // nur für diese Seite
    }
  }

  // solange die Listen fehlen oder eine nicht zu laden war, gilt die gemerkte Stimme als vorhanden
  #da(s: string): boolean {
    if (!stimmenListe.geladen) return true;
    const bereiche: StimmBereich[] = s.startsWith("klon:") ? ["privat", "fremd"] : ["katalog"];
    return bereiche.some((b) => stimmenListe.fehler[b] || stimmenListe[b].some((x) => s === (b === "katalog" ? `katalog:${x.name}` : `klon:${x.id}`)));
  }

  #ausgang(): string | null {
    if (this.#eingestellt) return `katalog:${this.#eingestellt}`;
    const { privat, fremd, katalog } = stimmenListe;
    const eigene = privat.find((s) => ZEIT_STIMME.test(s.name)) ?? privat[0] ?? fremd[0];
    return eigene ? `klon:${eigene.id}` : katalog[0] ? `katalog:${katalog[0].name}` : null;
  }
}

export const stimmgedaechtnis = new Stimmgedaechtnis();
