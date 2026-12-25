// Datei aus der Kellerwolke wählen: Vorlesen und Dialog nehmen Texte, zeitgenau nimmt Ton und Video. Die App sieht dort nur
// Namen; erst die Wahl stellt eine Anfrage, mit deren Recht sie die Datei liest.
import { gehe, istMedium, waehlen, type WahlEintrag, type WahlZweck } from "appkern-oberflaeche";
import type { Art } from "./typen";

const istText = (e: WahlEintrag) => (e.inhaltstyp ?? "").startsWith("text/") && !/\.(srt|vtt)$/i.test(e.name);

export function dateizweck(art: Art): WahlZweck {
  const zeitgenau = art === "zeitgenau";
  return {
    auftrag: "vertonen",
    quelle: (a) => String(a.eingabe.plan_id),
    ergebnis: ["vertonung"],
    einzeln: true,
    waehlbar: zeitgenau ? (e) => istMedium(e.inhaltstyp) : istText,
    ordnerAdresse: (id) => `vertonen/neu/${art}/kellerwolke/${id}`,
    woerter: {
      tun: "Weiter", symbol: zeitgenau ? "fa-clock" : "fa-file-lines", fertig: "vertont", offen: "noch nicht vertont",
      gruppe: zeitgenau ? "Ton & Video" : "Texte",
      leer: zeitgenau ? "Hier liegt kein Ton und kein Video." : "Hier liegt kein Text.",
      andere: zeitgenau ? "kein Ton" : "kein Text",
      nichtWaehlbar: zeitgenau ? "Zeitgenau geht mit Ton und Video" : "Vorlesen geht mit Texten",
      hinweis: "Die App sieht hier nur Namen. Lesen darf sie eine Datei erst, wenn du sie wählst.",
      hinweisKurz: "Lesen darf die App nur, was du wählst.",
      anleitung: zeitgenau ? "Aufnahme anklicken, dann Weiter. Fehlt das Transkript, lässt es sich gleich anlegen." : "Text anklicken, dann Weiter.",
    },
    starten: async (ids) => {
      const { anfrage } = await waehlen(ids[0], zeitgenau ? "neu_sprechen" : "vorlesen");
      gehe(`vertonen/neu/${art}/anfrage/${anfrage.id}`);
      return "";
    },
  };
}
