#!/usr/bin/env python3
"""Holt Krankenkassenprämien je Gemeinde (Bundesamt für Gesundheit) und Mieten je Kanton (Bundesamt für Statistik).

Schreibt daten/wohnen.json. Die Mieten erscheinen einmal im Jahr unter einer neuen Nummer, siehe MIETEN.
"""
import datetime
import io
import json
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import bauen

DATEN = Path(__file__).parent.parent / "daten"
PRAEMIEN = "https://www.priminfo.admin.ch/downloads/praemienregionen-{}.xlsx"
MIETEN = 36398447  # Tabelle «Mietpreis pro m2 nach Zimmerzahl und Kanton», Ausgabe 2024
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def hole(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "gemeindecheck-generator"}), timeout=60) as r:
        return r.read()


def blatt(datei, name):
    """Zeilen eines Tabellenblatts als Listen, ohne Zusatzpaket gelesen."""
    z = zipfile.ZipFile(io.BytesIO(datei))
    texte = ["".join(t.text or "" for t in si.iter(NS + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))] if "xl/sharedStrings.xml" in z.namelist() else []
    ziele = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    for s in ET.fromstring(z.read("xl/workbook.xml")).iter(NS + "sheet"):
        if s.get("name") == name:
            pfad = ziele[s.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")]
            break
    else:
        raise SystemExit(f"Blatt {name} fehlt")
    for zeile in ET.fromstring(z.read("xl/" + pfad.removeprefix("/xl/").removeprefix("/"))).iter(NS + "row"):
        raus = {}
        for c in zeile.iter(NS + "c"):
            v = c.find(NS + "v")
            if c.get("t") == "inlineStr":
                v = c.find(f"{NS}is/{NS}t")
            if v is not None:
                spalte = 0
                for b in re.match("[A-Z]+", c.get("r"))[0]:
                    spalte = spalte * 26 + ord(b) - 64
                raus[spalte - 1] = texte[int(v.text)] if c.get("t") == "s" else v.text
        yield raus


def main():
    gemeinden = json.loads((DATEN / "gemeinden.json").read_text(encoding="utf-8"))["gemeinden"]
    heute = datetime.date.today()
    for jahr in (heute.year + (heute.month >= 11), heute.year):  # die Prämien fürs Folgejahr erscheinen im Herbst
        try:
            datei = hole(PRAEMIEN.format(jahr))
            break
        except urllib.error.HTTPError:
            continue
    else:
        raise SystemExit("Keine Prämien gefunden")
    praemien = {}
    for z in blatt(datei, "D_PRIM"):
        if 6 in z and re.fullmatch(r"\d+(\.0)?", str(z.get(0, ""))) and z[0].split(".")[0] in gemeinden:
            praemien[z[0].split(".")[0]] = [round(float(z[i]), 1) for i in (4, 5, 6)]
    fehlt = [g["amtlich"] for nr, g in gemeinden.items() if nr not in praemien]
    # Ganz neue Fusionen fehlen im Verzeichnis noch. Sie erhalten die häufigste Prämie ihrer Nachbarn im selben Kanton
    neu = {}
    for nr, g in gemeinden.items():
        if nr not in praemien:
            nah = [tuple(praemien[n]) for n in g["nachbarn"] if n in praemien and gemeinden[n]["kanton"] == g["kanton"]]
            if nah:
                neu[nr] = list(max(set(nah), key=nah.count))
    praemien |= neu
    if neu:
        print("Prämie der Nachbarn verwendet für: " + ", ".join(gemeinden[nr]["amtlich"] for nr in neu))
    if len(fehlt) > 10 or len(praemien) != len(gemeinden) or any(not 50 < k < j < e < 900 for k, j, e in praemien.values()):
        raise SystemExit("Prämien fehlen oder sind unglaubwürdig: " + ", ".join(fehlt[:20]))

    norm = lambda s: re.sub(r"[^a-zäöü]", "", s.lower().replace("a.rh.", "ausserrhoden").replace("i.rh.", "innerrhoden"))
    kantone, mieten, miet_jahr = {norm(n): k for k, n in bauen.KANTONE.items()}, {}, None
    datei = hole(f"https://dam-api.bfs.admin.ch/hub/api/dam/assets/{MIETEN}/master")
    miet_jahr = max(int(t) for t in re.findall(r'name="(\d{4})"', zipfile.ZipFile(io.BytesIO(datei)).read("xl/workbook.xml").decode()))
    for z in blatt(datei, str(miet_jahr)):
        k = kantone.get(norm(str(z.get(0, ""))))
        if k:
            wert = lambda i: round(float(z[i]), 1) if re.fullmatch(r"[\d.]+", str(z.get(i, ""))) else None
            mieten[k] = [wert(i) for i in (1, 3, 5, 7, 9, 11, 13)]  # alle, dann 1 bis 6+ Zimmer
    fehlt = {g["kanton"] for g in gemeinden.values()} - set(mieten)
    if fehlt or any(not m[0] or not 8 < m[0] < 40 for m in mieten.values()):
        raise SystemExit(f"Mieten fehlen oder sind unglaubwürdig: {fehlt}")
    stand = heute.strftime("%d.%m.%Y")
    (DATEN / "wohnen.json").write_text(json.dumps({
        "praemien": {"jahr": jahr, "stand": stand, "quelle": "Bundesamt für Gesundheit, mittlere Prämien", "url": "https://www.priminfo.admin.ch/de/downloads/aktuell",
                     "gemeinden": praemien},
        "mieten": {"jahr": miet_jahr, "stand": stand, "quelle": "Bundesamt für Statistik, Mietpreis pro m²", "url": f"https://www.bfs.admin.ch/asset/de/{MIETEN}",
                   "kantone": mieten}}, ensure_ascii=False, separators=(",", ":")).replace('],"', '],\n"') + "\n", encoding="utf-8")
    print(f"Prämien {jahr} für {len(praemien)} Gemeinden, Mieten {miet_jahr} für {len(mieten)} Kantone")


if __name__ == "__main__":
    main()
