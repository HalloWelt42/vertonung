<script lang="ts">
  // Einstellungen als dichtes Formular (Entwurf 3, TV-29): links die Bereiche und die Suche, in der Mitte je Einstellung eine
  // Zeile mit Beschriftung und Feld in einer Flucht, rechts die Erklärung der gerade berührten. Was es gibt, sagt allein das
  // Backend (Titel, Art, Gruppe, Beschreibung); diese Seite kennt nur die Reihenfolge der Bereiche. Gespeichert wird zusammen.
  import { onMount, tick, type Snippet } from "svelte";
  import { Darstellung, einstellungen, einstellungenLaden, einstellungenSpeichern, einstellungenVerwerfen, einstellungSetzen, geraet, navigation, seitenFehler, Suchfeld, type Feld } from "appkern-oberflaeche";
  import { telefonkopf } from "../lib/telefonkopf.svelte";
  import Wert from "../teile/einstellungen/Wert.svelte";

  const REIHENFOLGE = ["Sprechen", "Einpassen", "Hintergrund", "Ergebnis", "Stimmen", "Transkript", "Sprecher", "Aufnahmen", "Modelle & Dienste", "Verbindungen"];
  let suche = $state("");
  let gewaehlt = $state<string | null>(null);
  let tippt = $state(false);                       // ein Feld übernimmt seinen Text erst beim Verlassen, Speichern geht schon vorher
  let fehler = $state("");
  let speichert = $state(false);
  let gespeichert = $state(false);     // die Taste selbst sagt es; eine Meldung läge über ihr
  let staende = $state<Record<string, string>>({});    // was der Dienst hinter einer Auswahl gerade meldet
  let blatt = $state<HTMLElement>();
  const geaendert = $derived(Object.keys(einstellungen.entwurf).length > 0 || tippt);
  const woerter = $derived(suche.toLocaleLowerCase("de").split(/\s+/).filter(Boolean));
  const passt = (f: Feld) => { const text = `${f.titel} ${f.beschreibung} ${f.gruppe}`.toLocaleLowerCase("de"); return woerter.every((w) => text.includes(w)); };
  const platz = (g: string) => (REIHENFOLGE.includes(g) ? REIHENFOLGE.indexOf(g) : REIHENFOLGE.length);
  const gruppen = $derived.by(() => {
    const namen = [...new Set(einstellungen.felder.map((f) => f.gruppe ?? "Allgemein"))].sort((a, b) => platz(a) - platz(b));
    return namen.map((name) => ({ name, felder: einstellungen.felder.filter((f) => (f.gruppe ?? "Allgemein") === name && passt(f)) })).filter((g) => g.felder.length);
  });
  const feld = $derived(einstellungen.felder.find((f) => f.name === gewaehlt) ?? gruppen[0]?.felder[0]);
  const aktiv = $derived(gruppen.find((g) => g.felder.some((f) => f.name === feld?.name))?.name);
  const HERKUNFT: Record<string, string> = { umgebung: "Kommt aus der Umgebung; ein eigener Wert geht vor.", fest: "Beim Ausrollen festgelegt, hier nicht änderbar." };

  // einstellungen/<bereich> springt dorthin (etwa aus der Meldung über eine gestörte Verbindung)
  const kurz = (name: string) => name.toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss").replace(/[^a-z0-9]+/g, "-");
  onMount(async () => {
    try { await einstellungenLaden(); } catch (f) { fehler = seitenFehler(f); return; }
    await tick();
    const ziel = navigation.seite === "einstellungen" && gruppen.find((g) => kurz(g.name) === navigation.teile[0]);
    if (ziel) springen(ziel.name);
  });
  telefonkopf(() => kopf);

  const eigenerWert = (f: Feld) => f.herkunft === "gespeichert" ? einstellungen.entwurf[f.name] !== null : f.name in einstellungen.entwurf;
  const zuruecksetzen = (f: Feld) => (f.herkunft === "gespeichert" ? einstellungSetzen(f.name, null) : einstellungSetzen(f.name, f.wert));
  function standard(f: Feld): string {
    if (f.art === "geheimnis") return "leer";
    if (f.art === "schalter") return f.vorgabe ? "an" : "aus";
    if (Array.isArray(f.vorgabe)) return f.vorgabe.join(", ") || "leer";
    const w = typeof f.vorgabe === "number" ? f.vorgabe.toLocaleString("de-DE") : String(f.vorgabe ?? "");
    return [f.beschriftungen[w] ?? w, f.einheit].filter(Boolean).join(" ").trim() || "leer";
  }
  function springen(name: string) {
    gewaehlt = gruppen.find((g) => g.name === name)?.felder[0]?.name ?? null;
    const ziel = blatt?.querySelector<HTMLElement>(`[data-gruppe="${CSS.escape(name)}"]`);
    if (ziel && blatt) blatt.scrollTo({ top: ziel.offsetTop });
  }
  async function speichern() {
    speichert = true;
    tippt = false;
    fehler = "";
    try { await einstellungenSpeichern(); gespeichert = true; }
    catch (f) { fehler = seitenFehler(f); }
    finally { speichert = false; }
  }
</script>

{#snippet speichertasten()}
  <button class={["wh-taste", { quadrat: geraet.mobil }]} disabled={!geaendert || speichert} title="Verwerfen" aria-label="Verwerfen" onclick={() => { tippt = false; einstellungenVerwerfen(); fehler = ""; }}>{#if geraet.mobil}<i class="fa-solid fa-rotate-left"></i>{:else}Verwerfen{/if}</button>
  <button class={["wh-taste haupt", { quadrat: geraet.mobil }]} disabled={!geaendert || speichert} title="Speichern" aria-label="Speichern" onclick={speichern}>{#if geraet.mobil}<i class="fa-solid fa-floppy-disk"></i>{:else}<span class="ve-speichern">{gespeichert && !geaendert ? "Gespeichert" : "Speichern"}</span>{/if}</button>
{/snippet}
{#snippet kopf(marken: Snippet)}<div class="wh-kopfzeile"><b>Einstellungen</b>{@render marken()}{#if geaendert}{@render speichertasten()}{:else}<Darstellung />{/if}</div>{/snippet}
{#snippet standardtaste(f: Feld)}<button class="wh-taste quadrat still" title="Auf Standard: {standard(f)}" aria-label="{f.titel} auf Standard" disabled={f.herkunft === "fest" || !eigenerWert(f)} onclick={() => zuruecksetzen(f)}><i class="fa-solid fa-rotate-left"></i></button>{/snippet}

<div class={["vt-platz", { hoch: geraet.mobil && !geraet.quer, quer: geraet.quer }]}>
  {#if !geraet.mobil}<div class="vt-leiste"><Suchfeld bind:wert={suche} klasse="wh-suche" placeholder="Einstellung suchen" aria-label="Einstellung suchen" /><div class="vt-gruppe">{@render speichertasten()}</div></div>{/if}
  {#if fehler}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{fehler}</p>{/if}
  <div class={["ve-spalten", { telefon: geraet.mobil }]}>
    {#if !geraet.mobil}
      <nav class="vl-feld ve-bereiche" aria-label="Bereiche">{#each gruppen as g (g.name)}<button class={{ an: g.name === aktiv }} aria-pressed={g.name === aktiv} onclick={() => springen(g.name)}>{g.name}{#if g.felder.some((f) => f.name in einstellungen.entwurf)}<i class="fa-solid fa-pen" title="geändert"></i>{/if}</button>{/each}</nav>
    {/if}
    <section class={["vl-feld", { telefon: geraet.mobil }]}><div class="vl-rollen ve-formular" bind:this={blatt} oninput={() => (tippt = true)} onfocusout={() => (tippt = false)}>
      {#each gruppen as g (g.name)}
        <h2 data-gruppe={g.name}>{g.name}</h2>
        {#each g.felder as f (f.name)}
          <div class={["ve-zeile", { an: f.name === feld?.name && !geraet.mobil, neu: f.name in einstellungen.entwurf }]} role="group" aria-label={f.titel} onpointerenter={() => (gewaehlt = f.name)} onfocusin={() => (gewaehlt = f.name)}>
            <span class="ve-name">{f.titel}{#if geraet.mobil}<button class="ve-erklaeren" title="Erklärung" aria-label="Erklärung zu {f.titel}" aria-expanded={gewaehlt === f.name} onclick={() => (gewaehlt = gewaehlt === f.name ? null : f.name)}><i class="fa-solid fa-circle-info"></i></button>{/if}</span>
            <div class="ve-wert"><Wert feld={f} onstand={(s) => (staende[f.name] = s)} /></div>
            {@render standardtaste(f)}
            {#if geraet.mobil && gewaehlt === f.name}<p class="ve-text">{f.beschreibung}{#if staende[f.name]}<br />Stand: {staende[f.name]}{/if}</p>{/if}
          </div>
        {/each}
      {:else}<p class="vt-leer">{einstellungen.felder.length ? "Nichts gefunden." : fehler ? "" : "Lädt ..."}</p>{/each}
    </div></section>
    {#if !geraet.mobil}
      <aside class="vl-feld ve-erklaerung">{#if feld}<h2>{feld.titel}</h2><p>{feld.beschreibung}</p><p class="vl-leise">Standard: {standard(feld)}</p>{#if staende[feld.name]}<p class="vl-leise">Stand: {staende[feld.name]}</p>{/if}{#if HERKUNFT[feld.herkunft]}<p class="vl-leise">{HERKUNFT[feld.herkunft]}</p>{/if}{/if}</aside>
    {/if}
  </div>
  {#if geraet.quer}<div class="wh-querleiste">{@render speichertasten()}</div>{/if}
</div>
