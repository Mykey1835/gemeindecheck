#!/usr/bin/env python3
"""Holt die Steuerbelastung nach Lohn für alle Gemeinden (Eidgenössische Steuerverwaltung) und schreibt daten/steuerlast.json.

Die letzte Tabelle dieser Art ist von 2018, danach gibt es nur noch den Steuerrechner des Bundes. Einmal genügt,
nach Fusionen nochmals starten. Neue Gemeinden ohne eigene Zahlen erhalten das Mittel ihres Kantons.
"""
import json
import statistics
from collections import defaultdict
from pathlib import Path

import wohnen

DATEN = Path(__file__).parent.parent / "daten"
URL = "https://www.estv.admin.ch/dam/de/sd-web/u8ENqfdNX1ci/statistik-belastung-gden-2018-de.xlsx"
PROFILE = ["Ledig", "VOK", "VMK"]  # ledig, verheiratet ohne Kinder, verheiratet mit zwei Kindern


def main():
    gemeinden = json.loads((DATEN / "gemeinden.json").read_text(encoding="utf-8"))["gemeinden"]
    datei, werte, bund, lohn = wohnen.hole(URL), defaultdict(list), [], None
    for blatt in PROFILE:
        hier, bundeszeile = {}, None
        for z in wohnen.blatt(datei, blatt):
            if str(z.get(3)) in ("12500", "12500.0"):
                spalten = [i for i in range(3, 40) if i in z]
                neu = [round(float(z[i])) for i in spalten]
                if lohn and neu != lohn:
                    raise SystemExit("Die Lohnstufen sind nicht überall gleich")
                lohn = neu
            elif lohn and all(i in z for i in spalten):
                zahlen = [round(float(z[i]) * 100) for i in spalten]  # Hundertstelprozent
                if str(z.get(1, "")).split(".")[0].isdigit():
                    hier[str(z[1]).split(".")[0]] = zahlen
                elif str(z.get(0, "")).strip() == "DBSt":
                    bundeszeile = zahlen
        if not bundeszeile or len(hier) < 2000:
            raise SystemExit(f"Blatt {blatt}: {len(hier)} Gemeinden, Bundessteuer {'da' if bundeszeile else 'fehlt'}")
        bund.append(bundeszeile)
        je_kanton = defaultdict(list)
        for nr, g in gemeinden.items():
            if nr in hier:
                je_kanton[g["kanton"]].append(hier[nr])
        for nr, g in gemeinden.items():
            werte[nr].append(hier.get(nr) or [round(statistics.median(s)) for s in zip(*je_kanton[g["kanton"]])])
    ohne = [g["amtlich"] for nr, g in gemeinden.items() if nr not in hier]
    zeilen = ",\n".join(f'"{nr}":{json.dumps(w, separators=(",", ":"))}' for nr, w in werte.items())
    (DATEN / "steuerlast.json").write_text(
        f'{{"jahr":2018,"quelle":"Eidgenössische Steuerverwaltung, Steuerbelastung in den Gemeinden","url":"https://www.estv.admin.ch/de/steuerbelastung-in-den-gemeinden",\n'
        f'"lohn":{json.dumps(lohn)},\n"bund":{json.dumps(bund, separators=(",", ":"))},\n"geschaetzt":{json.dumps([nr for nr in gemeinden if nr not in hier])},\n"gemeinden":{{\n{zeilen}\n}}}}\n', encoding="utf-8")
    print(f"Steuerbelastung 2018 für {len(werte)} Gemeinden, davon {len(ohne)} mit dem Mittel des Kantons: " + ", ".join(ohne))


if __name__ == "__main__":
    main()
