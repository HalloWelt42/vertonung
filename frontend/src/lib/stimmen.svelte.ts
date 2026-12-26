// Stimmen für Auswahlfelder, einmal geladen und geteilt: Katalog (feste Stimmen des Sprechdienstes), fremde und private
// Klonstimmen. Eine Wahl hat einen Schlüssel ("katalog:<name>", "klon:<kennung>") wie im Backend; "katalog:" ohne Namen
// ist die Vorgabe des Sprechdienstes.
import * as api from "./api";
import type { Stimme, StimmBereich, StimmWahl } from "./typen";

export const stimmenListe = $state({ katalog: [] as Stimme[], fremd: [] as Stimme[], privat: [] as Stimme[], geladen: false,
  fehler: { katalog: "", fremd: "", privat: "" } as Record<StimmBereich, string> });

export async function stimmenLaden(): Promise<void> {
  const bereiche: StimmBereich[] = ["katalog", "fremd", "privat"];
  const antworten = await Promise.allSettled(bereiche.map((b) => api.stimmen(b)));
  bereiche.forEach((b, i) => {
    const a = antworten[i];
    stimmenListe[b] = a.status === "fulfilled" ? a.value : [];
    stimmenListe.fehler[b] = a.status === "rejected" ? (a.reason as Error).message : "";
  });
  stimmenListe.geladen = true;
}

export function schluessel(w: StimmWahl | null | undefined): string {
  if (!w) return "";
  return w.art === "klon" ? `klon:${w.knoten_id}` : `katalog:${w.name ?? ""}`;
}

export function alsWahl(s: string): StimmWahl {
  const [art, rest] = [s.slice(0, s.indexOf(":")), s.slice(s.indexOf(":") + 1)];
  return art === "klon" ? { art: "klon", knoten_id: rest } : { art: "katalog", name: rest || null };
}

const VORGABE = "Vorgabe des Sprechdienstes";       // nur noch in älteren Plänen

export interface Stimmoption { wert: string; titel: string; kurz: string }

/** Alle wählbaren Stimmen; eine gewählte, die nicht (mehr) in der Liste steht, kommt dazu, damit ihr Feld nie leer ist */
export function stimmOptionen(gewaehlt?: StimmWahl | null): Stimmoption[] {
  const option = (wert: string, name: string, woher: string) => ({ wert, titel: `${name} · ${woher}`, kurz: name });
  const alle: Stimmoption[] = [
    ...stimmenListe.fremd.map((s) => option(`klon:${s.id}`, s.name, "fremd")),
    ...stimmenListe.privat.map((s) => option(`klon:${s.id}`, s.name, "privat")),
    ...stimmenListe.katalog.map((s) => option(`katalog:${s.name}`, s.name, "Katalog")),
  ];
  const wert = schluessel(gewaehlt);
  if (!wert || alle.some((o) => o.wert === wert)) return alle;
  if (wert === "katalog:") return [{ wert, titel: VORGABE, kurz: "Vorgabe" }, ...alle];
  const name = gewaehlt?.art === "katalog" ? gewaehlt.name! : "Klonstimme";
  return [option(wert, name, stimmenListe.geladen ? "nicht da" : "lädt"), ...alle];
}
