#!/usr/bin/env python3
"""Holt die Strompreise der ElCom von LINDAS und schreibt daten/strom.json.

Gemeinden mit mehreren Netzbetreibern behalten alle Betreiber, der günstigste steht zuerst.
"""
import csv
import datetime
import io
import json
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

DATEN = Path(__file__).parent.parent / "daten"
KANTON = 3  # Luzern
KATEGORIEN = ["H1", "H2", "H4", "H7"]  # 1600, 2500, 4500 und 13000 kWh pro Jahr
BASIS = "https://energy.ld.admin.ch/elcom/electricityprice"
KOPF = f"PREFIX d: <{BASIS}/dimension/> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "
GRAPH = "GRAPH <https://lindas.admin.ch/elcom/electricityprice>"


def frage(sparql):
    req = urllib.request.Request("https://lindas.admin.ch/query",
                                 data=urllib.parse.urlencode({"query": KOPF + sparql}).encode(),
                                 headers={"Accept": "text/csv", "User-Agent": "gemeindecheck-generator"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))


def main():
    gemeinden = json.loads((DATEN / "gemeinden.json").read_text(encoding="utf-8"))["gemeinden"]
    orte = " ".join(f"<https://ld.admin.ch/municipality/{nr}>" for nr in gemeinden)
    kat = " ".join(f"<{BASIS}/category/{k}>" for k in KATEGORIEN)
    jahr = max(int(z["j"]) for z in frage(
        f"SELECT DISTINCT ?j WHERE {{ {GRAPH} {{ ?o d:municipality <https://ld.admin.ch/municipality/{next(iter(gemeinden))}>; d:period ?j }} }}"))
    # Die Tarife fürs Folgejahr erscheinen im September. Sie gelten erst ab Januar, sind aber schon ab Dezember gefragt.
    heute = datetime.date.today()
    jahr = min(jahr, heute.year + (heute.month == 12))
    preise = defaultdict(lambda: defaultdict(dict))
    for z in frage(f"""SELECT ?m ?j ?k ?op ?t WHERE {{ {GRAPH} {{
        VALUES ?m {{ {orte} }} VALUES ?k {{ {kat} }} VALUES ?j {{ '{jahr}'^^xsd:gYear '{jahr - 1}'^^xsd:gYear }}
        ?o d:municipality ?m; d:period ?j; d:category ?k; d:operator ?op; d:product <{BASIS}/product/standard>; d:total ?t }} }}"""):
        preise[z["m"].split("/")[-1], z["op"].split("/")[-1]][z["j"]][z["k"].split("/")[-1]] = float(z["t"])
    betreiber = " ".join(f"<{BASIS}/operator/{o}>" for o in {o for _, o in preise})
    namen = {z["o"].split("/")[-1]: z["n"] for z in frage(
        f"SELECT DISTINCT ?o ?n WHERE {{ VALUES ?o {{ {betreiber} }} ?o <http://schema.org/name> ?n }}")}
    mittel = {}
    for z in frage(f"""SELECT ?r ?t WHERE {{ {GRAPH} {{ ?r d:period '{jahr}'^^xsd:gYear; d:product <{BASIS}/product/standard>; d:total ?t
        FILTER(STRSTARTS(STR(?r), "{BASIS}-swiss/") || STRSTARTS(STR(?r), "{BASIS}-canton/observation/{KANTON}-")) }} }}"""):
        ort, name = z["r"].split("/observation/")
        teile = name.split("-")
        k = teile[0] if ort.endswith("-swiss") else teile[1]
        if k in KATEGORIEN:
            mittel.setdefault("schweiz" if ort.endswith("-swiss") else "kanton", {})[k] = float(z["t"])
    liste = {}
    for nr, g in gemeinden.items():
        l = []
        for (m, op), j in preise.items():
            if m != nr or not set(KATEGORIEN) <= set(j[str(jahr)]):
                continue
            l.append({"name": namen[op], "preis": {k: j[str(jahr)][k] for k in KATEGORIEN},
                      "vorjahr": j[str(jahr - 1)].get("H4")})
        if not l:
            raise SystemExit(f"Kein Strompreis {jahr} für {g['name']}")
        liste[nr] = sorted(l, key=lambda b: (b["preis"]["H4"], b["name"]))
    if set(mittel) != {"schweiz", "kanton"} or any(set(m) != set(KATEGORIEN) for m in mittel.values()):
        raise SystemExit("Mittelwerte für Schweiz oder Kanton fehlen")
    (DATEN / "strom.json").write_text(json.dumps({
        "jahr": jahr, "stand": heute.strftime("%d.%m.%Y"), "quelle": "ElCom, offene Daten auf LINDAS",
        "url": "https://www.strompreis.elcom.admin.ch", **mittel, "gemeinden": liste}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Strompreise {jahr} für {len(liste)} Gemeinden")


if __name__ == "__main__":
    main()
