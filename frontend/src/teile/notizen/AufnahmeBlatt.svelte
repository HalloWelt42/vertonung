<script lang="ts">
  // Die laufende Aufnahme: Text zum Mitlesen, unten Zeit, Pegel, Marke, Pause, Fertig. Jedes Stück liegt sofort auf dem
  // Gerät; "Fertig" lädt hoch und nimmt den mitgehörten Text als Text der Notiz.
  import { tick } from "svelte";
  import { aufnahme, aufnahmeAbbrechen, aufnahmeBeenden, aufnahmeFortsetzen, aufnahmeMarker, aufnahmePause, aufnahmeVerwerfen, Auswahl, geraet, HaltenTaste, marke, mitschriftAbwarten, quelleWechseln } from "appkern-oberflaeche";
  import { mikrofon } from "../../lib/mikrofon.svelte";
  import { notizen } from "../../lib/notizen.svelte";
  import * as tapi from "../../transkription/lib/api";
  import { fortsetzung } from "../../transkription/lib/fortsetzung.svelte";
  import { einstellungWert } from "../../lib/api";

  let { onfertig, onfehler }: { onfertig: (id: string) => void; onfehler: (meldung: string) => void } = $props();

  let name = $state("");
  let ordner = $state(notizen.filter.ordner ?? "");
  let text = $state<HTMLElement>();
  const speichert = $derived(mikrofon.speichert);
  const ziel = $derived(fortsetzung.ziel);
  const ordnerwahl = $derived([{ wert: "", titel: "Ohne Ordner" }, ...notizen.ordner.map((o) => ({ wert: o.ordner, titel: o.ordner }))]);
  const mikrofone = $derived([{ wert: "", titel: "Standard" }, ...aufnahme.geraete.filter((g) => g.id && g.id !== "default").map((g) => ({ wert: g.id, titel: g.name }))]);
  const lage = $derived(aufnahme.pausiert ? "Pause" : aufnahme.signal === "still" ? "Vom Mikrofon kommt nichts" : aufnahme.live ? aufnahme.liveStand || "hört zu ..." : "Ohne Mitschrift");

  $effect(() => {
    void aufnahme.mitschrift.length;
    void tick().then(() => text?.scrollTo({ top: text.scrollHeight }));
  });

  async function fertig() {
    mikrofon.speichert = true;
    const an = fortsetzung.ziel;
    try {
      const f = await aufnahmeBeenden(name);
      if (!f) return;
      let id: string;
      if (an) {
        await tapi.fortsetzen(an.aufnahmeId, f.daten, f.info);
        id = an.aufnahmeId;
      } else {
        id = (await tapi.aufnahmeAblegen(f.daten, f.info, ordner)).id;
        await mitschriftAbwarten();
        if (aufnahme.mitschrift.length) {
          const sprache = (await einstellungWert<string>("hoer_sprache").catch(() => null)) ?? "de";
          await tapi.ausMitschrift({ quelle_id: id, name: f.info.name.replace(/\.[^.]+$/, ""), sprache: sprache === "auto" ? "de" : sprache, stuecke: $state.snapshot(aufnahme.mitschrift) });
        }
      }
      await aufnahmeVerwerfen(f.info.id);               // angekommen: auf dem Gerät nicht mehr nötig
      onfertig(id);
    } catch (f) {
      onfehler((f as Error).message);
    } finally {
      fortsetzung.ziel = null;
      mikrofon.speichert = false;
    }
  }

  async function abbrechen() {
    await aufnahmeAbbrechen();
    fortsetzung.ziel = null;
    notizen.zeigtAufnahme = false;
  }
</script>

<div class={["wh-blatt tn-blatt", { telefon: geraet.mobil }]}>
  <div class={["tn-kopf", { "wh-telefon": geraet.mobil }]}>
    {#if ziel}<h2 title={ziel.name}>Weiter in {ziel.name}</h2>{:else}<input class="tn-name" bind:value={name} placeholder="Neue Notiz" aria-label="Name der Notiz" />{/if}
    {#if !ziel && notizen.ordner.length}<div class="wh-feld tn-ordnerfeld"><Auswahl bind:wert={ordner} optionen={ordnerwahl} titel="Ordner" /></div>{/if}
    {#if mikrofone.length > 2}<div class="wh-feld tn-ordnerfeld"><Auswahl wert={aufnahme.geraet} optionen={mikrofone} titel="Mikrofon" symbol="fa-microphone" onwahl={(g) => void quelleWechseln(g)} /></div>{/if}
    <button class={["wh-taste quadrat", { an: aufnahme.live }]} title={aufnahme.live ? "Mitschrift an" : "Mitschrift aus"} aria-label="Mitschrift" aria-pressed={aufnahme.live} onclick={() => (aufnahme.live = !aufnahme.live)}><i class="fa-solid fa-closed-captioning"></i></button>
    <HaltenTaste klasse="wh-taste quadrat" titel="Aufnahme verwerfen: 1 Sekunde halten. Nichts wird gespeichert." gesperrt={speichert} onausgeloest={abbrechen}><i class="fa-solid fa-trash-can"></i></HaltenTaste>
  </div>
  {#if aufnahme.fehler}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>{aufnahme.fehler}</p>{/if}
  {#if aufnahme.signal === "angehalten"}<p class="vt-fehler" role="alert"><i class="fa-solid fa-triangle-exclamation"></i>Der Browser hält das Mikrofon an.<button class="wh-taste" onclick={() => void aufnahmeFortsetzen()}>Fortsetzen</button></p>{/if}
  <div class="tn-text" bind:this={text}>
    {#each aufnahme.mitschrift as s, i (i)}<div class="tn-satz"><span>{marke((ziel?.ab_s ?? 0) + s.start)}</span><div>{s.text}</div></div>{/each}
    <div class="tn-satz"><span>{marke((ziel?.ab_s ?? 0) + aufnahme.dauer_ms / 1000)}</span><div class="wh-leise">{speichert ? "Speichert ..." : lage}</div></div>
  </div>
</div>

<div class={["vt-fuss tn-aufnahmefuss", { "eng wh-telefon": geraet.mobil }]}>
  <span class={["tn-punkt", { pause: aufnahme.pausiert }]}></span><span class="tn-dauer">{marke(aufnahme.dauer_ms / 1000)}</span>
  <span class="tn-pegel" aria-hidden="true">{#each aufnahme.pegel as p, i (i)}<i style:height="{Math.max(6, p)}%"></i>{/each}</span>
  <button class={["wh-taste", { quadrat: geraet.mobil }]} title="Marke setzen" aria-label="Marke setzen" disabled={speichert} onclick={aufnahmeMarker}><i class="fa-solid fa-bookmark"></i>{geraet.mobil ? "" : "Marke"}{#if aufnahme.marker.length}<span class="wh-zahl">{aufnahme.marker.length}</span>{/if}</button>
  <button class={["wh-taste", { quadrat: geraet.mobil }]} title={aufnahme.pausiert ? "Weiter" : "Pause"} aria-label={aufnahme.pausiert ? "Weiter" : "Pause"} disabled={speichert} onclick={aufnahmePause}><i class="fa-solid {aufnahme.pausiert ? 'fa-play' : 'fa-pause'}"></i>{geraet.mobil ? "" : aufnahme.pausiert ? "Weiter" : "Pause"}</button>
  <button class="wh-taste haupt" disabled={speichert} onclick={() => void fertig()}><i class="fa-solid {speichert ? 'fa-circle-notch fa-spin' : 'fa-check'}"></i>Fertig</button>
</div>
