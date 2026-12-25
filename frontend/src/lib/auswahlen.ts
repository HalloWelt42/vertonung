// Möglichkeiten der Auswahlfelder, an einer Stelle für Anlegen und Plan
import { SPRACHEN, type Format } from "./typen";

export const FORMATE: { wert: Format; titel: string; kurz: string }[] = [
  { wert: "mp3", titel: "MP3, 24 kHz mono", kurz: "MP3" }, { wert: "wav", titel: "WAV, 24 kHz mono", kurz: "WAV" },
  { wert: "flac", titel: "FLAC, 24 kHz mono", kurz: "FLAC" }, { wert: "ogg", titel: "OGG Opus, 24 kHz mono", kurz: "OGG" }];
export const SPRECHTEMPI = [0.8, 0.9, 1.0, 1.1, 1.2].map((t) => ({ wert: t, titel: `${Math.round(t * 100)} %` }));
export const SPRACHWAHL = Object.entries(SPRACHEN).map(([wert, titel]) => ({ wert, titel }));
export const WIEDERGABETEMPI = [0.75, 1, 1.25, 1.5, 2];
