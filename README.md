# gemeindecheck.ch

Statische Webseite mit Startseite (Suche und Kantonsauswahl), einer Seite pro Kanton (Karte) und einer pro Gemeinde. Erfasst sind alle Gemeinden der Schweiz.

## Bauen

```bash
python3 bauen.py
```

Das Ergebnis liegt in `dist/`. Es braucht nur Python, keine weiteren Pakete. Der Bau bricht ab, wenn ein interner Link ins Leere führt.

## Daten auffrischen

| Befehl | Quelle | Ergebnis |
|---|---|---|
| `python3 holen/strom.py` | ElCom über LINDAS | `daten/strom.json` |
| `python3 holen/steuern.py` | Dienststelle Steuern Kanton Luzern (PDF, braucht `pdftotext`) | `daten/steuern.json`, Schlüssel `LU` |
| `python3 holen/wohnen.py` | Prämien vom Bundesamt für Gesundheit, Mieten vom Bundesamt für Statistik | `daten/wohnen.json` |
| `python3 holen/steuerlast.py` | Eidgenössische Steuerverwaltung, letzte Tabelle für alle Gemeinden von 2018 | `daten/steuerlast.json` |
| `python3 holen/orte.py` | OpenStreetMap | `daten/orte/`, eine Datei pro Kanton |
| `python3 holen/grenzen.py` | swisstopo, Bezirke über LINDAS | `daten/gemeinden.json`, `daten/grenzen.json` |

`grenzen.py` und `steuerlast.py` laufen nicht automatisch. Einmal im Jahr ab Dezember von Hand starten, wenn Gemeinden fusionieren, danach die anderen Befehle. Welche Gemeinden dabei sind, steht oben in der Datei.

Auf GitHub läuft das einmal im Monat von selbst (`.github/workflows/webseite.yml`). Jeder Stand auf `main` wird veröffentlicht.

## Von Hand gepflegt

- `daten/foerderung.json`: Fördergelder nach Kanton, ohne Eintrag gilt `standard`. Beiträge einer Gemeinde kommen unter `gemeinden`, Schlüssel ist die BFS-Nummer, Wert eine Liste von Sätzen.
- `daten/zusatz.json`: Einwohner, Schulhinweis und Anlässe einzelner Gemeinden. Vergangene Anlässe verschwinden von selbst.
- `daten/seite.json`: Webadresse, Zähler für die Statistik (`zaehler`, Kürzel bei GoatCounter, `null` schaltet sie aus), Impressum (Liste von Zeilen) und Partnerfirma für Offerten (`partner`).
- `daten/steuern.json`: Steuerfüsse aller Kantone ausser Luzern, bisher Zug.
- `holen/wohnen.py`: Nummer der Mietpreis-Tabelle, sie ändert mit jeder Ausgabe.

## Offerten von Handwerkern

In französisch- und italienischsprachigen Gemeinden zeigt die Seite nur Betriebe zum direkten Anfragen, siehe `OHNE_OFFERTEN` in `bauen.py`.

Der Besucher wählt das Vorhaben und freiwillig Wunschbetriebe, auch eigene Handwerker. Die Anfrage geht per E-Mail an die Partnerfirma aus `daten/seite.json`, sie holt die Offerten ein und schickt den Vergleich. Betreiberin der Webseite ist sie nicht, siehe Impressum.

Die Betriebe stammen aus OpenStreetMap und sind nicht geprüft. Die Anfrage entsteht im Browser und wird über das E-Mail-Programm des Besuchers verschickt. Es gibt keinen Server und keine gespeicherten Anfragen.
