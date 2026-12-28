<script lang="ts">
  // Das Bedienelement einer Einstellung: Haken, Zahl mit Einheit, Auswahlliste, Text, Geheimnis oder Liste
  import { onMount } from "svelte";
  import { Auswahl, einstellungsAngebot, einstellungSetzen, einstellungsGeheimnis, einstellungsWert, kopieren, PaarListe, toast, type Angebot, type Feld, type Option } from "appkern-oberflaeche";

  let { feld, onstand }: { feld: Feld; onstand: (stand: string) => void } = $props();
  const EIGEN = "\u0000eigen";
  let angebot = $state<Angebot | null>(null);
  let eigen = $state(false);
  let offen = $state<string | null>(null);         // aufgedecktes Geheimnis
  let zahltext = $state<string | null>(null);      // solange man eine Zahl tippt
  const entwurf = $derived(einstellungsWert(feld.name));
  const wert = $derived(entwurf === null ? feld.vorgabe : entwurf);
  const fest = $derived(feld.herkunft === "fest");
  const setzen = (w: unknown) => einstellungSetzen(feld.name, w);
  const liste = $derived((wert as string[] | null) ?? []);
  const stellen = $derived(String(feld.schritt ?? 1).split(".")[1]?.length ?? 0);
  const zahl = $derived(typeof wert === "number" ? wert.toLocaleString("de-DE", { minimumFractionDigits: stellen, maximumFractionDigits: stellen, useGrouping: false }) : "");

  onMount(() => {
    if (feld.angebot) void einstellungsAngebot(feld.name).then((a) => { angebot = a; onstand(a.stand); }).catch(() => (angebot = { optionen: [], zweite: [], eigener_wert: true, stand: "" }));
  });
  const optionen = $derived.by((): Option[] => {
    if (!feld.angebot) return feld.optionen.map((o) => ({ wert: o, titel: feld.beschriftungen[o] ?? o, hinweis: "" }));
    const alle = [...(angebot?.optionen ?? [])];
    for (const w of feld.art === "liste" ? liste : [String(wert ?? "")]) if (w && !alle.some((o) => o.wert === w)) alle.unshift({ wert: w, titel: w, hinweis: angebot ? "eingetragen" : "" });
    if (feld.art !== "liste" && angebot?.eigener_wert) alle.push({ wert: EIGEN, titel: "Eigener Wert ...", hinweis: "" });
    return alle;
  });
  function zahlSetzen(text: string) {
    zahltext = null;
    const n = Number(text.replace(",", "."));
    if (!text.trim() || Number.isNaN(n)) return;
    setzen(Math.max(feld.kleinste ?? -Infinity, Math.min(feld.groesste ?? Infinity, Number(n.toFixed(stellen)))));
  }
  const schritt = (d: number) => zahlSetzen(String(Number(wert) + d * (feld.schritt ?? 1)));
  async function aufdecken() {
    try { offen = offen === null ? await einstellungsGeheimnis(feld.name) : null; }
    catch (f) { toast((f as Error).message, "warn"); }
  }
  async function geheimKopieren() {
    try { toast((await kopieren(offen ?? (await einstellungsGeheimnis(feld.name)))) ? "Kopiert" : "Kopieren ging nicht"); }
    catch (f) { toast((f as Error).message, "warn"); }
  }
  const umschalten = (w: string) => setzen(liste.includes(w) ? liste.filter((x) => x !== w) : [...liste, w]);
</script>

{#if feld.art === "schalter"}
  <input type="checkbox" class="vl-haken" aria-label={feld.titel} checked={Boolean(wert)} disabled={fest} onchange={(e) => setzen(e.currentTarget.checked)} />
{:else if feld.art === "zahl"}
  <span class="ve-zahl"><input class="wh-eingabe" inputmode="decimal" aria-label={feld.titel} disabled={fest} value={zahltext ?? zahl} oninput={(e) => (zahltext = e.currentTarget.value)} onchange={(e) => zahlSetzen(e.currentTarget.value)}
    onkeydown={(e) => { if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); schritt(e.key === "ArrowUp" ? 1 : -1); } }} /><span class="vl-leise">{feld.einheit}</span></span>
{:else if feld.paar}
  <div class="ve-breit"><PaarListe paar={feld.paar} wert={liste} erste={angebot?.optionen ?? []} zweite={angebot?.zweite ?? []} titel={feld.titel} onaendern={setzen} /></div>
{:else if feld.art === "liste"}
  {#if feld.angebot}<div class="ve-breit ve-haken">{#each optionen as o (o.wert)}<label class="vl-ja" title={o.hinweis}><input type="checkbox" class="vl-haken" checked={liste.includes(o.wert)} onchange={() => umschalten(o.wert)} />{o.titel}</label>{:else}<span class="vl-leise">Nichts zur Wahl</span>{/each}</div>
  {:else}<input class="wh-eingabe" aria-label={feld.titel} placeholder="mit Komma getrennt" disabled={fest} value={liste.join(", ")} onchange={(e) => setzen(e.currentTarget.value.split(",").map((x) => x.trim()).filter(Boolean))} />{/if}
{:else if feld.art === "geheimnis"}
  <span class="ve-geheim"><input class="wh-eingabe" type={offen === null ? "password" : "text"} autocomplete="off" aria-label={feld.titel} disabled={fest} placeholder={feld.gesetzt ? "gesetzt" : "leer"} value={feld.name && typeof entwurf === "string" && entwurf !== feld.wert ? entwurf : offen ?? ""} onchange={(e) => e.currentTarget.value && setzen(e.currentTarget.value)} />
    <button class="wh-taste quadrat still" title={offen === null ? "Aufdecken" : "Verdecken"} aria-label={offen === null ? "Aufdecken" : "Verdecken"} disabled={!feld.gesetzt} onclick={aufdecken}><i class="fa-solid {offen === null ? 'fa-eye' : 'fa-eye-slash'}"></i></button>
    <button class="wh-taste quadrat still" title="Kopieren" aria-label="Kopieren" disabled={!feld.gesetzt} onclick={geheimKopieren}><i class="fa-solid fa-copy"></i></button></span>
{:else if (feld.angebot && !eigen) || feld.optionen.length}
  <div class="wh-feld"><Auswahl titel={feld.titel} wert={String(wert ?? "")} {optionen} platzhalter="Standard des Dienstes" onwahl={(w) => (w === EIGEN ? (eigen = true) : setzen(w))} /></div>
{:else}
  <input class="wh-eingabe" aria-label={feld.titel} disabled={fest} value={String(wert ?? "")} onchange={(e) => setzen(e.currentTarget.value.trim())} />
{/if}
