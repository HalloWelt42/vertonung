---
zweck: "Macht aus Text Sprache und aus Sprache Text, für alle Apps: Vorlesen mit Katalogstimmen und eigenen Klonstimmen, Tonnotizen aufnehmen, Aufnahmen und Videos transkribieren, Sprecher erkennen, Videos anderer Apps vertonen."
geraet: [pi]
abhaengigkeiten: [kellerwolke, leitstelle, klangwerk, appkern]
daten:
  - "Pi: `{{wurzel}}/daten/vertonung.sqlite` (Pläne, Aufträge, Freigaben der Stimmen, Einstellungen, Suche über die Notizen); `abspielen/` (Fassungen zum Anhören, entstehen neu), `abschnitte/` (Ton je Plan bis zum Zusammensetzen) und `referenzen/` (geholte Stimmproben, Zwischenspeicher)"
  - "Kellerwolke: Stimmen mit ihren Proben und die Ergebnisse, im Zweig `Apps/Vertonung` und neben den Quellen; Notizen mit Ton und Text unter `Apps/Vertonung/Aufnahmen`, dazu Sprecherprofile und Wörterbuch"
sicherung:
  - "nach der Regel des Appkerns eine Kopie von `vertonung.sqlite` nach `{{wurzel}}/sicherungen`, wöchentlich und vor dem Ausrollen (nur, wenn die jüngste älter als 24 Stunden ist), nie ohne Änderung, höchstens drei Stände (Einstellungen, Sicherung); das Werkzeug Sicherungen holt sie täglich nach `~/Sicherungen/vertonung/pi`"
  - "Stimmen und Ergebnisse liegen in der Kellerwolke und hängen an deren Sicherung"
schluessel_orte:
  - "Pi: `{{wurzel}}/.env`: Adresse und App-Schlüssel der Kellerwolke als feste Einstellung (VERTONUNG_FEST_KELLERWOLKE_*), vom Ausrollen gesetzt (HELF-77); in der Oberfläche nur angezeigt"
  - "Pi: `{{wurzel}}/.env`: Schlüssel und Adresse der Leitstelle als feste Einstellung (VERTONUNG_FEST_LEITSTELLE_*), vom Ausrollen gesetzt (HELF-77); in der Oberfläche nur angezeigt"
  - "Pi: `{{wurzel}}/.env`, Modus 0600, für Werte, die nicht ins Repo gehören"
  - "Pi: `{{wurzel}}/zertifikate/`, Blattzertifikat mit Schlüssel aus der Hausstelle (vom Ausrollen)"
einrichten: einrichten.sh
stand: 423394d
---

# Vertonung

## Zweck

Die Vertonung spricht Text für alle Apps: aus dem Katalog des Sprechdienstes (neun feste Stimmen) oder mit eigenen
Klonstimmen aus einer Probe. Kurze Texte kommen über `/sprechen` sofort zurück, als Strom mit Vorpuffer zum
Vorlesen und für Gespräche als laufender Ton, der schon beim Rechnen erklingt; lange Texte laufen als Plan in Abschnitten und landen als MP3 (mono, 24 kHz) neben ihrer Quelle in der
[[Kellerwolke]]. Zahlen, Geld, Datum und Abkürzungen schreibt sie fürs Sprechen aus. Private Stimmen bekommt eine App
nur, wenn sie auf der Erlaubnisliste steht; der Server erzwingt das.

Unter Notizen nimmt sie auf und schreibt mit, ordnet Aufnahmen und Texte, erkennt Sprecher und sucht mitten im Text
(HELF-653, HELF-657). Der Text liegt als `<Name>.transkript.json` neben seiner Aufnahme (Format `transkript/1`). Andere
Apps bestellen Transkripte über die Aktion `transkribieren` der Kellerwolke oder direkt über `/api/v1/transkribieren`;
[[Klartext]] legt Notizen über `/api/v1/notizen` auf seine Seiten. Format, Qualität und Kanäle einer Aufnahme wählt man vorher;
nimmt der Browser etwas anderes auf, wandelt der Auftrag `umwandeln` die Datei über den Tondienst um. Misslingt das,
bleibt sie, wie sie ankam (HELF-713).

Gerechnet wird nie auf dem Pi: Sprechen, Klonen, Hören und Sprecher erkennen kommen aus dem [[Klangwerk]] über die [[Leitstelle]], ebenso die
Tonarbeit (messen, blenden, legen, kodieren) über den Tondienst; im Container gibt es kein ffmpeg. Kunden sind unter
anderem [[Assistent]] (Vorlesen), [[Zusage]] (Ansagen), [[Medienpool]] und [[TubeVault]] (Nachvertoner).

Auf dem Pi läuft sie als Compose-Projekt aus `compose.pi.yml` hinter ihrem Vorschaltdienst `vorne`. Adresse:
{{adresse}}.

## Was sie braucht

- Pi nach [[Grundlage Pi]] mit Docker; Mac nach [[Grundlage Mac]] für Entwicklung, Ausrollen und Hausstelle (für die
  Tests der Entwicklung auch ffmpeg am Mac).
- [[Kellerwolke]]: Konto zum Anmelden und ein App-Schlüssel für die Vertonung, den das Ausrollen besorgt.
- [[Leitstelle]]: Anwendung "Vertonung" mit den Fähigkeiten aus `deploy/ausrollen.toml` (Abschnitt `[zugaenge]`); das
  Ausrollen legt sie an oder übernimmt sie und prüft, dass die Leitstelle den Tondienst meldet (fehlt er, ist das eine
  Warnung, kein Abbruch).
- [[Klangwerk]] am Mac mit den Diensten sprechen, klonen, hoeren, sprecher, trennen und ton (über den [[Maschinenraum]]).

## Neu einrichten

Zwei Wege. Aus der Sicherung: die jüngste Kopie von `vertonung.sqlite` zurückspielen; dann sind Einstellungen,
Freigaben der Stimmen und offene Pläne wie vorher, Stimmen und Ergebnisse liegen in der Kellerwolke. Frisch: leere
Datenbank, Adresse und App-Schlüssel der Kellerwolke vom Ausrollen, Leitstelle unter Einstellungen; die Stimmen findet sie in der
Kellerwolke wieder.

### 1. Repo und Entwicklungsumgebung am Mac

```
git clone {{repo}} {{ordner}}
cd {{ordner}} && ./einrichten.sh
```

Python-Umgebung, Oberfläche, Appkern auf einen Commit, Git-Haken; das Ausrollen prüft mit dieser Umgebung.

Probe: `test -f frontend/dist/index.html && backend/.venv/bin/python -c "import appkern"` endet ohne Fehler.

### 2. Ordner auf dem Pi

Auf dem Pi `mkdir -p {{wurzel}}/daten {{wurzel}}/sicherungen` (sonst legt Docker sie für root an). Aus der Sicherung die jüngste Kopie als
`{{wurzel}}/daten/vertonung.sqlite` ablegen (Besitzer `pi`).

Probe: `stat -c %U {{wurzel}}/daten` meldet `pi`.

### 3. Ausrollen

Am Mac `tools/ausrollen.sh`: Tests, Appkern-Stand, Tondienst bei der Leitstelle, Zertifikat, Bau, Start und Prüfung von
Fassung, HTTP/2 und Symbolen. Vorher läuft `handbuch freigabe` (Prüfung der Seite, Probelauf, Handbuch).

Probe: `curl -s --cacert "$(mkcert -CAROOT)/rootCA.pem" {{adresse}}/api/v1/app` meldet `"fassung": "{{fassung}}"`.

### 4. Erste Einrichtung

Entfällt: Adresse und App-Schlüssel der [[Kellerwolke]] setzt das Ausrollen als feste Einstellungen (Konto unter
`[zugaenge]` in `deploy/ausrollen.toml`, neuer Schlüssel nur mit `tools/ausrollen.sh --zugaenge-erneuern`). Nach dem
ersten Ausrollen {{adresse}} öffnen und mit dem eigenen Kellerwolke-Konto anmelden.

Probe: `/api/v1/app` meldet `"einrichtung_noetig": false` und den Besitzer.

### 5. Leitstelle, Tondienst und Stimmen

Den Zugang zur [[Leitstelle]] besorgt das Ausrollen (anlegen oder übernehmen, Schlüssel als feste Einstellung in
`{{wurzel}}/.env`, erneuern mit `tools/ausrollen.sh --zugaenge-erneuern`); unter Einstellungen, Verbindungen steht er
mit Schloss. Aus der Sicherung steht der Rest im Verzeichnis; frisch "Tondienst" wählen und "Adresse dieser App" auf
{{adresse}} setzen. Unter Sprechen "Standardstimme" und "Ersatzstimme" aus dem Katalog wählen (leer: die Vorgabe des
Sprechdienstes). Unter Stimmen bei "Private Stimmen für" je Eintrag eine App aus den Zugängen der Kellerwolke und
"alle privaten Stimmen" oder eine bestimmte Stimme wählen (Erlaubnisliste); der Medienpool bekommt nur einzelne.
Unter "Modelle & Dienste" steht "Modell zum Übersetzen" (Vorgabe `qwen/qwen3-next-80b`): die Vertonung nennt dieses Modell bei
jeder Anfrage, die Leitstelle wählt nie selbst; die Auswahl zeigt nur Modelle, die die Leitstelle der App fürs
Übersetzen anbietet. Damit Musik und Geräusche bleiben, muss am Mac der Dienst `klangwerk-stimme-entfernen`
stehen ([[Klangwerk]]).

Probe: unter Einstellungen, Verbindungen sind Kellerwolke und Leitstelle grün, und ein kurzer Text spricht hörbar mit
einer Katalogstimme.

## Sicherung und Rückspielen

Nach der Regel der Sicherung aus dem [[Appkern]] legt die App einmal je Woche, das Ausrollen vor dem Neustart (nur,
wenn die jüngste älter als 24 Stunden ist) eine stimmige Kopie von `vertonung.sqlite` nach
`{{wurzel}}/sicherungen/vertonung-<Zeit>.sqlite`; hat sich seit der jüngsten nichts geändert, entsteht keine, und
höchstens drei bleiben (Werte unter Einstellungen, Sicherung). Das Werkzeug Sicherungen am Mac holt sie täglich nach
`~/Sicherungen/vertonung/pi` (Stand in `~/Sicherungen/LIESMICH.md`). `abspielen/`, `abschnitte/` und `referenzen/` sind
Zwischenstände und brauchen keine Sicherung; Stimmen und Ergebnisse hängen an der Sicherung der Kellerwolke.

Zurückspielen: auf dem Pi im Ordner {{wurzel}} `docker compose -f compose.pi.yml stop vertonung`, die Kopie als
`daten/vertonung.sqlite` ablegen (alte `-wal` und `-shm` daneben entfernen), `docker compose -f compose.pi.yml start
vertonung`. Probe wie in Schritt 3.

## Wenn etwas klemmt

Seit der Reparatur HELF-247 unterscheidet die Prüfsumme eine neue Synthesefassung. Ein bisher gesprochener Plan kann
deshalb als "ältere Sprachausgabe" erscheinen, geändert ist er nicht (HELF-644): Beim nächsten beauftragten Lauf wird der Ton mit den reparierten Sprachdiensten
neu erzeugt. Der Text wird dadurch nicht erneut übersetzt. Frühere Audiofassungen im Zwischenspeicher bleiben erhalten;
die Reparatur löscht weder vorhandene Aufnahmen noch sichtbaren Verlauf. Unveränderte neue Ergebnisse werden weiter
wiederverwendet.

Die Aussetzerprüfung berücksichtigt das gewählte Tempo: Ein absichtlich schneller gesprochener Abschnitt wird nicht
wegen seiner kürzeren Dauer wiederholt oder durch eine andere Stimme ersetzt (HELF-245).

- Sprechen scheitert: die Leitstelle meldet keinen Sprechdienst (Klangwerk sprechen nicht gestartet, oder der Mac
  schläft); Aufträge warten über den Appkern und versuchen es erneut.
- In der Liste fehlen die Videos aus [[TubeVault]]: in den Einstellungen unter Verbindungen steht keine Adresse, oder sie
  antwortet nicht (Mehr, Verbindungen). Die Adresse mit https eintragen; durch die gemeinsame Anmeldung kommt die Vertonung
  mit ihrem Schlüssel der [[Kellerwolke]].
- Ein Dienstauftrag (etwa eine Nachvertonung aus [[TubeVault]]) endet vorzeitig: unter Aufträge wiederholen, oder dort, wo
  er bestellt wurde. Transkript, Übersetzung und schon gesprochene Abschnitte bleiben, es geht beim nächsten Abschnitt
  weiter (TV-21). Einen Neustart der Leitstelle wartet der Auftrag selbst ab.
- Eine Vertonung spricht nur auf einem Rechner: der Dienst zum Klonen muss auf beiden Macs liegen und frei gegeben sein, und
  "Gleichzeitig sprechen" in den Einstellungen muss mindestens 2 sein. Die Rechner teilen sich die Abschnitte selbst auf:
  wer frei ist, nimmt den nächsten.
- Im Dialog antwortet einer zu früh oder zu spät: "An Sprecherwechseln schneiden" muss in den Einstellungen an sein. Kommt
  ein Video ohne Sprecher, erkennt die Vertonung sie dann vorher selbst und teilt an Satzenden. Welcher
  Dienst das macht, steht unter "Sprecher zum Schneiden aus"; fällt er aus, trennt der Dienst für die Sprechertrennung
  (Protokoll "sprecher.ohne_trennung"). Scheitert auch das, geht die Vertonung mit den groben Abschnitten weiter.
- Ein Satz wird zu schnell gesprochen: zuerst zählt die Pause bis zum nächsten, dann darf der nächste etwas später
  beginnen ("Später beginnen höchstens"), dann wird knapper übersetzt, erst zuletzt schneller gesprochen (TV-24).
- Musik und Geräusche fehlen in der Tonspur: "Musik und Geräusche behalten" muss an sein und der Dienst zum Entfernen der
  Stimme bei der Leitstelle stehen (Klangwerk stimme-entfernen). Fällt er aus, wird die Vertonung mit der Stimme allein
  fertig (Protokoll "vertonen.ohne_hintergrund"); danach einfach noch einmal vertonen. Ist unter der Sprache nichts zu
  hören, bleibt es immer bei der Stimme.
- Transkribieren hängt: die Leitstelle meldet keinen Hördienst (Klangwerk hoeren nicht gestartet, oder der Mac schläft);
  Aufträge warten und laufen am nächsten Abschnitt weiter.
- Das Mikrofon geht nicht: die Seite muss über HTTPS kommen ({{adresse}}), und das Gerät muss der Hausstelle vertrauen.
- Eine Aufnahme steht als "Wird nachgereicht" in der Liste: beim Fertigstellen fehlte das Netz oder die Kellerwolke. Die
  offene Seite versucht es alle 30 Sekunden selbst, der Pfeil sofort. "Nur auf diesem Gerät" heißt, der Server hat davon
  noch nichts; dann den Pfeil drücken.
- Eine Notiz endet mitten im Satz: das Gerät war mindestens zehn Minuten weg (Akku, Seite zu, Netz), der Server hat das
  Angekommene abgelegt (Protokoll "aufnahme.abgerissen"). Die Notizen auf demselben Gerät öffnen, dann kommt der Rest dazu.
  Die Frist steht in den Einstellungen unter "Abgerissene Aufnahme ablegen nach".
- Laufende Aufnahmen liegen auf dem Server unter `aufnahmen-laufend/<Kennung>` im Datenordner, je Stück eine Datei. Beendete
  räumt der Server sofort weg, von abgerissenen hebt er die Stücke 30 Tage auf. Unter 2 GB freiem Platz nimmt er keine
  Stücke mehr an; die Aufnahme läuft dann nur auf dem Gerät weiter.
- "Dieses Gerät kann nichts mehr ablegen": der Speicher des Browsers ist voll. Die Aufnahme läuft weiter, liegt aber nur
  in der offenen Seite; "Fertig" lädt sie ganz hoch.
- Eine Notiz liegt nicht im gewählten Format: der Auftrag "Aufnahme umwandeln" wartet auf den Tondienst oder ist
  gescheitert, siehe Aufträge.
- "Weiter aufnehmen" meldet übersteuerten Ton: der Tondienst ist älter als Klangwerk 0.11.2.
- In einem Transkript fehlt Gesprochenes: was der Hördienst auch beim zweiten Mal nicht sicher hört, steht als
  `erzeugt_mit.luecken` in der Transkriptdatei. Neu transkribieren; der bisherige Stand bleibt als Version.
- Fachwörter kommen falsch an: unter Notizen, Mehr, Wörterbuch fehlt das Wort.
- Die Suche findet einen Text nicht: sie kennt nur die eigenen Notizen, nicht die Transkripte, die andere Apps bestellen.
- Tonarbeit scheitert: kein Tondienst bei der Leitstelle (Klangwerk ton); das Ausrollen warnt schon davor.
- Übersetzen scheitert, weil die Leitstelle das Modell nicht kennt oder der App nicht freigibt: unter "Modell zum
  Übersetzen" ein Modell aus der Auswahl wählen.
- Eine App bekommt eine private Stimme nicht: sie steht nicht auf der Erlaubnisliste unter Stimmen ("Private Stimmen
  für"); das ist Absicht. Dort die App und die Stimme wählen und speichern.
- Unter "Private Stimmen für" fehlen die Apps: die Liste kommt aus der Kellerwolke (ab Fassung 0.88); ist sie nicht
  erreichbar oder älter, sagt das der Hinweis darunter.
- Das Ausrollen wartet lange: es wartet auf eine Lücke ohne laufenden Auftrag (bis vier Stunden); `--sofort` rollt
  trotzdem aus.
