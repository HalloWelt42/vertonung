// Was beim Transkribieren gewählt ist, für eine Notiz wie für mehrere auf einmal
import type { SprecherWeg } from "../../transkription/lib/sprecherwahl";

export interface Hoerangaben { sprache: string; sprecher: SprecherWeg; anzahl: number | null; hoerdienst: string | null; trenndienst: string | null }
export const HOERANGABEN: Hoerangaben = { sprache: "de", sprecher: "ohne", anzahl: null, hoerdienst: null, trenndienst: null };

/** Für den Auftrag: nur, was zur gewählten Art passt */
export const alsAuftrag = (w: Hoerangaben) => ({ sprache: w.sprache, sprecher: w.sprecher, hoerdienst: w.hoerdienst,
  anzahl: w.sprecher !== "ohne" ? w.anzahl : null, trenndienst: w.sprecher === "trennung" ? w.trenndienst : null });
