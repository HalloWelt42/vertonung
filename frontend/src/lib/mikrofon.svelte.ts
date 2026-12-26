// Ein Mikrofon, zwei Zwecke: eine Stimmprobe (Stimmen) oder eine Notiz (mit Live-Mitschrift). Jeder Zweck hat seinen
// eigenen Gerätespeicher, damit eine liegen gebliebene Notiz nie als Stimme abgelegt wird. Gewechselt wird nur, solange
// nichts aufgenommen wird und keine Aufnahme auf eine Entscheidung wartet.
import { aufnahme, aufnahmeEinrichten, aufnehmen, type AufnahmeEinrichtung } from "appkern-oberflaeche";
import { fortsetzung } from "../transkription/lib/fortsetzung.svelte";
import { notizen } from "./notizen.svelte";
import { tonwahl } from "./tonwahl";

export type Zweck = "probe" | "notiz";
const EINRICHTUNG: Record<Zweck, AufnahmeEinrichtung> = {
  probe: { app: "vertonung", hoeren: null, name: "Probe" },
  notiz: { app: "vertonung-notizen", hoeren: "/hoeren", name: "Notiz", ton: () => tonwahl.wahl,
            server: { pfad: "/aufnahmen/laufend", angaben: () => ({ name: notizen.neu.name, ordner: notizen.neu.ordner ?? notizen.filter.ordner ?? "",
                                                                    fortsetzen: fortsetzung.ziel?.aufnahmeId }) } },
};

// `speichert`: beendet, wird gerade hochgeladen
export const mikrofon = $state<{ zweck: Zweck; speichert: boolean }>({ zweck: "probe", speichert: false });
export const belegt = () => aufnahme.laeuft || !!aufnahme.danach || mikrofon.speichert;
export const belegtFuer = (zweck: Zweck) => belegt() && mikrofon.zweck === zweck;

/** Stellt den Zweck ein; false, wenn gerade für etwas anderes aufgenommen wird */
export function mikrofonFuer(zweck: Zweck): boolean {
  if (belegt()) return mikrofon.zweck === zweck;
  aufnahmeEinrichten(EINRICHTUNG[zweck]);
  mikrofon.zweck = zweck;
  aufnahme.live = zweck === "notiz";
  return true;
}

export async function aufnehmenFuer(zweck: Zweck): Promise<void> {
  if (!belegt() && mikrofonFuer(zweck)) await aufnehmen();
}
