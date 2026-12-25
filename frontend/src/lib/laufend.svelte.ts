// Laufende und wartende Vertonungen, je Plan ihr Auftrag; eine Stelle für Liste und Plan. `fertig` ruft die Liste auf,
// wenn ein Lauf endet.
import { beiAuftrag, hole, type Auftrag, type Seite } from "appkern-oberflaeche";

export const laufend = $state<Record<string, Auftrag>>({});
const planVon = (a: Auftrag) => String(a.eingabe.plan_id);
const offen = (a: Auftrag) => a.zustand === "wartet" || a.zustand === "laeuft";

/** Verfolgt die Aufträge, bis die zurückgegebene Funktion aufgerufen wird */
export function laufendeVerfolgen(fertig: () => void): () => void {
  void hole<Seite<Auftrag>>("/auftraege?zustand=wartet&zustand=laeuft&grenze=200").then((s) => {
    const da = s.eintraege.filter((a) => a.art === "vertonen");
    for (const id of Object.keys(laufend)) if (!da.some((a) => planVon(a) === id)) delete laufend[id];
    for (const a of da) laufend[planVon(a)] = a;
  }).catch(() => {});
  return beiAuftrag((a) => {
    if (a.art !== "vertonen") return;
    if (offen(a)) laufend[planVon(a)] = a;
    else {
      delete laufend[planVon(a)];
      fertig();
    }
  });
}

export const anteil = (a: Auftrag) => (a.zustand === "laeuft" && a.fortschritt != null ? Math.round(a.fortschritt * 100) : null);

/** Kurz, was der Auftrag gerade tut: "wartet", "61 %" oder sein Schritt */
export function laufText(a: Auftrag): string {
  if (a.zustand === "wartet") return "wartet";
  const p = anteil(a);
  return p != null ? `${p} %` : a.schritt?.split(",")[0] || "läuft";
}
