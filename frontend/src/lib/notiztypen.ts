// Typen der Notizen (wie im Backend: app/transkription/notizen.py)
import type { Fundstelle } from "../transkription/lib/typen";

export interface Verwendung { app: string; kennung: string; titel: string; adresse: string | null }
export interface Laufend { id: string; zustand: string; fortschritt: number | null; schritt: string; phase: string | null }

export interface Notiz {
  id: string;
  name: string;
  ordner: string;                    // relativ zu Aufnahmen; leer: ohne Ordner
  art: "ton" | "video" | "text";     // text: die Aufnahme ist weg, ihr Text blieb
  groesse: number | null;
  dauer_s: number | null;
  geaendert_am: string;               // letzter Eingriff an der Datei
  aufgenommen_am: string;
  transkript_id: string | null;
  anfang: string;
  verwendet: Verwendung[];
  fundstellen: Fundstelle[];
  auftrag: Laufend | null;
}

export interface NotizenSeite {
  gesamt: number;
  alle: number;
  ohne_text: number;
  ordner: { ordner: string; anzahl: number }[];
  eintraege: Notiz[];
}

export interface Notizfilter { ordner: string | null; text: "ohne" | "mit" | null; sprache: string | null; sprecher: string | null }
