// Aufrufe der Schnittstelle der Vertonung (über `hole` der Schale: Anmeldung, Fehler, Verbindungsstand).
import { abfrage, ApiFehler, hochladen, hole, json, type Auftrag } from "appkern-oberflaeche";
import type { Notiz, Notizfilter, NotizenSeite } from "./notiztypen";
import type { Bereich, Plan, PlanAnlegen, PlanAntwort, Quellvorschau, Stimme, StimmAngaben, StimmBereich, Verzeichnis } from "./typen";
import { dort, type Geaendert, type NeuVertonen, type Tonspur, type Vertonung, type VertonungenSeite, type Vertonwahl, type Zeitachse, type Zustand } from "./vertonungstypen";

// Eine Datei aus der Kellerwolke (über eine Anfrage geöffnet): jeder Aufruf nennt die Anfrage.
export type AnfrageId = string | null | undefined;
const mit = (pfad: string, anfrage: AnfrageId) => `${pfad}${abfrage({ anfrage })}`;

// --- Stimmen ----------------------------------------------------------------------------------------------------

export const stimmen = (bereich: StimmBereich, suche = "") => hole<Stimme[]>(`/stimmen${abfrage({ bereich, suche })}`);
export const stimme = (id: string) => hole<Stimme>(`/stimmen/${id}`);
export const stimmeAendern = (id: string, angaben: StimmAngaben) =>
  hole<Stimme>(`/stimmen/${id}`, { method: "PATCH", ...json(angaben) });
export const stimmeLoeschen = (id: string) => hole<void>(`/stimmen/${id}`, { method: "DELETE" });
export const stimmeHochladen = (daten: Blob, name: string, bereich: Bereich, endung: string, referenztext = "") =>
  hochladen<Stimme>(`/api/v1/stimmen${abfrage({ name, bereich, endung, referenztext })}`, daten, name);
export const probeAdresse = (id: string) => `/api/v1/inhalt/stimmen/${id}/probe`;
export const katalogprobeAdresse = (name: string) => `/api/v1/inhalt/stimmen/katalog/${encodeURIComponent(name)}/probe`;

// --- Pläne ------------------------------------------------------------------------------------------------------

export const plaene = (o: { art?: string | null; suche?: string; ab?: number; anzahl?: number }) =>
  hole<Verzeichnis>(`/plaene${abfrage(o)}`);
export const planAnlegen = (a: PlanAnlegen) => hole<PlanAntwort>("/plaene", { method: "POST", ...json(a) });
export const plan = (id: string, anfrage?: AnfrageId) => hole<PlanAntwort>(mit(`/plaene/${id}`, anfrage));
export const planAendern = (id: string, p: Plan, stand: string, anfrage?: AnfrageId) =>
  hole<PlanAntwort>(mit(`/plaene/${id}`, anfrage), { method: "PATCH", ...json({ plan: p, stand }) });
export const vertonen = (id: string, anfrage?: AnfrageId) =>
  hole<Auftrag>(mit(`/plaene/${id}/vertonen`, anfrage), { method: "POST" });
export const planLoeschen = (id: string, anfrage?: AnfrageId) =>
  hole<void>(mit(`/plaene/${id}`, anfrage), { method: "DELETE" });
export const abschnittAdresse = (id: string, nr: number, stand?: string | null) =>
  `/api/v1/inhalt/plaene/${id}/abschnitte/${nr}${abfrage({ v: stand })}`;
export const ergebnisAdresse = (id: string, anfrage?: AnfrageId, stand?: string | null) =>
  `/api/v1/inhalt/plaene/${id}/ergebnis${abfrage({ anfrage, v: stand })}`;

// --- Quelle und Einstellungen -----------------------------------------------------------------------------------

export const quelle = (knotenId: string, anfrage?: AnfrageId) =>
  hole<Quellvorschau>(mit(`/quelle/${knotenId}`, anfrage));
export async function einstellungWert<T>(name: string): Promise<T | null> {
  const alle = await hole<{ name: string; wert: unknown }[]>("/einstellungen");
  return (alle.find((e) => e.name === name)?.wert as T) ?? null;
}
// Kein Transkript neben einer Aufnahme: sie als Auftrag transkribieren
export const transkribierenLassen = (knotenId: string, sprache: string, anfrage?: AnfrageId) =>
  hole<{ auftrag: string }>(`/quelle/${knotenId}/transkribieren${abfrage({ anfrage, sprache })}`, { method: "POST" });
// Der Plan neben einer Datei (Begleiter der Rolle vertonung), sonst null
export const planZurDatei = async (knotenId: string, anfrage?: AnfrageId) =>
  (await hole<{ id: string | null }>(mit(`/quelle/${knotenId}/plan`, anfrage))).id;

// --- Notizen ----------------------------------------------------------------------------------------------------
// Liste, Ordner und Umbenennen; Ton, Transkribieren und Löschen laufen über transkription/lib/api.ts

export const notizen = (o: Partial<Notizfilter> & { suche?: string; ab?: number; anzahl?: number }) =>
  hole<NotizenSeite>(`/notizen${abfrage({ ...o })}`);
export const notiz = (id: string) => hole<Notiz>(`/notizen/${id}`);
export const notizAendern = (id: string, a: { name?: string; ordner?: string }) =>
  hole<Notiz>(`/notizen/${id}`, { method: "PATCH", ...json(a) });
export const notizordnerAnlegen = (ordner: string) => hole<{ ordner: string }>("/notizen/ordner", { method: "POST", ...json({ ordner }) });
export const notizordnerLoeschen = (ordner: string) => hole<void>(`/notizen/ordner${abfrage({ ordner })}`, { method: "DELETE" });

// --- Alle Vertonungen, eigene und die der Videos ----------------------------------------------------------------

const v = (id: string) => `/vertonungen/${encodeURIComponent(id)}`;
const senden = (daten: unknown = {}) => ({ method: "POST", ...json(daten) });
export const vertonungen = (o: { zustand?: Zustand | null; suche?: string; ab?: number; anzahl?: number }) => hole<VertonungenSeite>(`/vertonungen${abfrage(o)}`);
export const vertonung = (id: string) => hole<Vertonung>(v(id));
export const erledigen = (ids: string[], erledigt: boolean) => hole<Geaendert>("/vertonungen/erledigt", senden({ ids, erledigt }));
export const vertonungenLoeschen = (ids: string[]) => hole<Geaendert>("/vertonungen/loeschen", senden({ ids }));
export const neuVertonen = (id: string, wunsch: NeuVertonen) => hole<Vertonung>(`${v(id)}/neu`, senden(wunsch));
export const erneutVersuchen = (id: string) => hole<Vertonung>(`${v(id)}/erneut`, senden());
export const laufAbbrechen = (id: string) => hole<void>(`${v(id)}/abbrechen`, senden());
export const vertonwahl = (id: string) => hole<Vertonwahl>(`${v(id)}/auswahl`);
export const spurLoeschen = (id: string, spur: string) => hole<void>(`${v(id)}/spuren/${spur}`, { method: "DELETE" });
export const spurAlsStandard = (id: string, spur: string) => hole<Vertonung>(`${v(id)}/spuren/${spur}/standard`, senden());
export const quelleAnhalten = (quelle: string, angehalten: boolean) => hole<void>(`/quellen/${quelle}/anhalten`, senden({ angehalten }));
/** null: es gibt noch keine; "gleich": seit `bekannt` hat sich nichts geändert */
export async function zeitachse(id: string, bekannt = ""): Promise<Zeitachse | null | "gleich"> {
  try {
    return await hole<Zeitachse | null>(`${v(id)}/zeitachse${abfrage({ bekannt })}`);
  } catch (f) {
    if (f instanceof ApiFehler && f.status === 304) return "gleich";
    throw f;
  }
}
export const bildAdresse = (video: string) => `/api/v1/inhalt/videos/${video}/bild`;
export const filmAdresse = (video: string) => `/api/v1/inhalt/videos/${video}/film`;
export const spurAdresse = (e: Vertonung, s: Tonspur) => e.plan_id ? ergebnisAdresse(e.plan_id, e.anfrage_id, s.datum)
  : `/api/v1/inhalt/videos/${dort(e)}/spuren/${s.id}`;
