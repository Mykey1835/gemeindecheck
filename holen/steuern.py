#!/usr/bin/env python3
"""Holt die Steuereinheiten der Gemeinden (PDF der Dienststelle Steuern Luzern) und schreibt sie nach daten/steuern.json, Schlüssel LU.

Braucht das Programm pdftotext (Paket poppler-utils).
"""
import datetime
import json
import re
import subprocess
import urllib.request
from pathlib import Path

DATEN = Path(__file__).parent.parent / "daten"
SEITE = "https://steuern.lu.ch/publikationen/nav_einheiten_tarife"


def hole(url):
    req = urllib.request.Request(url, headers={"User-Agent": "gemeindecheck-generator"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def main():
    gemeinden = json.loads((DATEN / "gemeinden.json").read_text(encoding="utf-8"))["gemeinden"]
    gemeinden = {nr: g for nr, g in gemeinden.items() if g["kanton"] == "LU"}
    links = re.findall(r'href="([^"]*/Steuereinheiten_(\d{4})_NP\.pdf[^"]*)"', hole(SEITE).decode("utf-8"))
    heute = datetime.date.today()
    pfad, jahr = max((l for l in links if int(l[1]) <= heute.year), key=lambda l: l[1])
    text = subprocess.run(["pdftotext", "-layout", "-", "-"], input=hole("https://steuern.lu.ch" + pfad.replace("&amp;", "&")),
                          capture_output=True, check=True).stdout.decode("utf-8")
    if f"Steuereinheiten {jahr}" not in text:
        raise SystemExit("Das PDF hat ein anderes Jahr als der Link")
    norm = lambda s: re.sub(r"[^a-zäöü]", "", s.lower())
    gefunden = {}
    for name, wert in re.findall(r"^ *([A-ZÄÖÜ][^\d\n]*?) {2,}(\d\.\d+) ", text, re.M):
        gefunden[norm(name)] = float(wert)
    werte, fehlt = {}, []
    for nr, g in gemeinden.items():
        n = norm(g["name"])
        treffer = gefunden.get(n) or gefunden.get(norm(re.sub(r" bei .*", "", g["name"])))
        if treffer is None or not 0.5 <= treffer <= 3.5:
            fehlt.append(g["name"])
        werte[nr] = treffer
    if fehlt:
        raise SystemExit("Kein Steuerfuss gefunden für: " + ", ".join(fehlt))
    pfad = DATEN / "steuern.json"
    alle = json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else {}
    alle["LU"] = {"jahr": int(jahr), "stand": heute.strftime("%d.%m.%Y"), "quelle": "Dienststelle Steuern des Kantons Luzern",
                  "url": SEITE, "einheit": "Einheiten", "steuerfuss": werte}
    pfad.write_text(json.dumps(alle, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Steuerfüsse {jahr} für {len(werte)} Gemeinden")


if __name__ == "__main__":
    main()
