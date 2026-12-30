# gemeindecheck.ch

Statische Webseite mit Startseite (Suche und Kantonsauswahl), einer Seite pro Kanton und einer pro Gemeinde. Erfasst sind alle 79 Gemeinden im Kanton Luzern.

## Bauen

```bash
python3 bauen.py
```

Das Ergebnis liegt in `dist/`. Es braucht nur Python, keine weiteren Pakete. Der Bau bricht ab, wenn ein interner Link ins Leere führt.

## Daten auffrischen

| Befehl | Quelle | Ergebnis |
|---|---|---|
| `python3 holen/strom.py` | ElCom über LINDAS | `daten/strom.json` |
| `python3 holen/steuern.py` | Dienststelle Steuern Kanton Luzern (PDF, braucht `pdftotext`) | `daten/steuern.json` |
| `python3 holen/orte.py` | OpenStreetMap, PLZ von swisstopo | `daten/orte.json` und PLZ in `daten/gemeinden.json` |

Auf GitHub läuft das einmal im Monat von selbst (`.github/workflows/webseite.yml`). Jeder Stand auf `main` wird veröffentlicht.

## Von Hand gepflegt

- `daten/foerderung.json`: Fördergelder. Beiträge einer Gemeinde kommen unter `gemeinden`, Schlüssel ist die BFS-Nummer, Wert eine Liste von Sätzen.
- `daten/zusatz.json`: Einwohner, Schulhinweis und Anlässe einzelner Gemeinden. Vergangene Anlässe verschwinden von selbst.
- `daten/seite.json`: Webadresse, Impressum (Liste von Zeilen) und Partnerfirma für Offerten (`partner`).
- `daten/gemeinden.json`: Namen, Wahlkreise und vereinfachte Grenzen. Die Kantonskarte entsteht beim Bauen aus den Gemeindekarten.

## Offerten von Handwerkern

Der Besucher wählt das Vorhaben und freiwillig Wunschbetriebe, auch eigene Handwerker. Die Anfrage geht per E-Mail an die Partnerfirma aus `daten/seite.json`, sie holt die Offerten ein und schickt den Vergleich. Betreiberin der Webseite ist sie nicht, siehe Impressum.

Die Betriebe stammen aus OpenStreetMap und sind nicht geprüft. Die Anfrage entsteht im Browser und wird über das E-Mail-Programm des Besuchers verschickt. Es gibt keinen Server und keine gespeicherten Anfragen.
