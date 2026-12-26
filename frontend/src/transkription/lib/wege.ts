// Wohin die Ansichten rund um Notizen führen; einzige Stelle für ihre Adressen. Eine Notiz steht unter
// notizen/<kennung>, die ausführliche Ansicht ihres Textes unter notizen/transkript/<kennung>, die ihres Tons unter
// notizen/aufnahme/<kennung>. Aus der Kellerwolke geöffnet hängt die Anfrage daran.
import { navigation } from "appkern-oberflaeche";

const mit = (weg: string, anfrage?: string | null) => (anfrage ? `${weg}/anfrage/${anfrage}` : weg);

export const LISTE = "notizen";
export const AUFNEHMEN = "notizen/aufnehmen";
export const KELLERWOLKE = "notizen/kellerwolke";
export const SPRECHER = "notizen/sprecher";
export const WOERTERBUCH = "notizen/woerterbuch";
export const notiz = (id: string) => `notizen/${id}`;
export const aufnahme = (id: string, anfrage?: string | null) => mit(`notizen/aufnahme/${id}`, anfrage);
export const transkript = (id: string, anfrage?: string | null) => mit(`notizen/transkript/${id}`, anfrage);
export const stelle = (id: string, zeit: number) => `notizen/transkript/${id}/${zeit}`;
export const sprecher = (id: string) => `${SPRECHER}/${id}`;
export const ordnerDerKellerwolke = (id: string | null) => (id ? `${KELLERWOLKE}/${id}` : KELLERWOLKE);

const UNTERSEITEN = ["transkript", "aufnahme", "kellerwolke", "sprecher", "woerterbuch"] as const;
export type Unterseite = (typeof UNTERSEITEN)[number];

/** Was gerade zu sehen ist: das Aufnehmen, eine Unterseite mit ihren Teilen oder die Liste mit der gewählten Notiz */
export function ort(): { aufnehmen: boolean; unterseite: Unterseite | null; kennung: string | null; rest: string[]; anfrage: string | null } {
  const [erster = null, ...rest] = navigation.seite === "notizen" ? navigation.teile : [];
  const anfrage = rest.includes("anfrage") ? rest[rest.indexOf("anfrage") + 1] ?? null : null;
  const unterseite = UNTERSEITEN.find((u) => u === erster) ?? null;
  if (erster === "aufnehmen") return { aufnehmen: true, unterseite: null, kennung: null, rest, anfrage };
  return unterseite ? { aufnehmen: false, unterseite, kennung: rest[0] ?? null, rest: rest.slice(1), anfrage }
                    : { aufnehmen: false, unterseite, kennung: erster, rest, anfrage };
}
