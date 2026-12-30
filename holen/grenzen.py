#!/usr/bin/env python3
"""Holt die Gemeinden der Deutschschweiz: Namen, Grenzen und PLZ von swisstopo, Bezirke von LINDAS.

Schreibt daten/gemeinden.json und daten/grenzen.json. Einmal im Jahr nötig, wenn Gemeinden fusionieren.
Die Grenzen sind vereinfacht. Gemeinsame Grenzstücke sind nur einmal gespeichert, darum passen Nachbarn lückenlos aneinander.
"""
import bisect
import csv
import datetime
import io
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATEN = Path(__file__).parent.parent / "daten"
KOPF = {"User-Agent": "gemeindecheck-generator"}
SCHWEIZ = (2485000, 1075000, 2834000, 1296000)

GANZ = {"ZH", "LU", "UR", "SZ", "OW", "NW", "GL", "ZG", "SO", "BS", "BL", "SH", "AR", "AI", "SG", "GR", "AG", "TG", "BE", "JU"}
# Fremdsprachige Gemeinden in sonst deutsch- oder romanischsprachigen Kantonen, nach Bezirk oder BFS-Nummer
OHNE_BEZIRK = {"Jura bernois", "Moesa", "Moësa"}
OHNE = {372,  # Evilard, mehrheitlich französisch
        3551, 3561,  # Brusio, Poschiavo
        3792,  # Bregaglia
        718}  # Clairval, Berner Jura
# Zweisprachige Kantone: nur diese Bezirke und Gemeinden sind deutschsprachig
MIT_BEZIRK = {"Sense", "Brig", "Goms", "Leuk", "Östlich Raron", "Westlich Raron", "Raron", "Visp"}
MIT_NAMEN = {"Jaun", "Fräschels", "Galmiz", "Gempenach", "Greng", "Gurmels", "Kerzers", "Kleinbösingen", "Meyriez", "Muntelier", "Murten", "Ried bei Kerzers", "Ulmiz"}


BEZIRK_DEUTSCH = {"See / Lac": "See", "La Gruyère": "Greyerz", "Küssnacht (SZ)": "Küssnacht", "Maloja / Maloggia": "Maloja", "Engiadina B./Val Müstair": "Engiadina Bassa/Val Müstair"}


def hole(url, daten=None, art="application/json"):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(daten).encode() if daten else None, headers=KOPF | {"Accept": art})
    for warte in (5, 20, None):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read().decode("utf-8")
        except OSError:
            if warte is None:
                raise
            time.sleep(warte)


def ebene(name, **mehr):
    """Alle Flächen einer swisstopo-Ebene. Liefert ein Kasten 200 Treffer (Grenze der Schnittstelle), wird er geviertelt."""
    def kasten(k):
        w, s, o, n = k
        r = json.loads(hole("https://api3.geo.admin.ch/rest/services/api/MapServer/identify?" + urllib.parse.urlencode({
            "layers": "all:" + name, "geometryType": "esriGeometryEnvelope", "geometry": f"{w},{s},{o},{n}", "tolerance": 0, "sr": 2056,
            "returnGeometry": "true", "geometryFormat": "geojson", "mapExtent": "0,0,0,0", "imageDisplay": "0,0,0", "limit": 200, **mehr})))["results"]
        if len(r) < 200:
            return r
        mx, my = (w + o) / 2, (s + n) / 2
        return [f for t in ((w, s, mx, my), (mx, s, o, my), (w, my, mx, n), (mx, my, o, n)) for f in kasten(t)]
    w, s, o, n = SCHWEIZ
    felder = [(x, y, x + 25000, y + 25000) for x in range(w, o, 25000) for y in range(s, n, 25000)]
    with ThreadPoolExecutor(4) as pool:
        return {f["featureId"]: f for l in pool.map(kasten, felder) for f in l}.values()


def ringe(f):
    geo = f["geometry"]
    polys = geo["coordinates"] if geo["type"] == "MultiPolygon" else [geo["coordinates"]]
    return [[tuple(p) for p in r[:-1]] for poly in polys for r in poly]


def flaeche(r):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1]))) / 2


def vereinfache(pkt, tol):
    """Douglas-Peucker, ohne Rekursion."""
    behalten, stapel = {0, len(pkt) - 1}, [(0, len(pkt) - 1)]
    while stapel:
        a, b = stapel.pop()
        (x1, y1), (x2, y2) = pkt[a], pkt[b]
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        weit, wo = 0, None
        for i in range(a + 1, b):
            x, y = pkt[i]
            t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / l2)) if l2 else 0
            d = (x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2
            if d > weit:
                weit, wo = d, i
        if weit > tol * tol:
            behalten.add(wo)
            stapel += [(a, wo), (wo, b)]
    return [pkt[i] for i in sorted(behalten)]


def topologie(gem, tol):
    """Zerlegt alle Grenzen in gemeinsame Stücke. Ergebnis: Stücke, Ringe je Gemeinde (Nummern, negativ = rückwärts) und Nachbarn."""
    kanten = defaultdict(set)
    for nr, rs in gem.items():
        for r in rs:
            for a, b in zip(r, r[1:] + r[:1]):
                kanten[min(a, b), max(a, b)].add(nr)
    ecken = defaultdict(set)  # Punkt -> Mengen von Gemeinden an seinen Kanten
    grad = Counter()
    for (a, b), g in kanten.items():
        for p in (a, b):
            ecken[p].add(frozenset(g))
            grad[p] += 1
    knoten = {p for p, g in ecken.items() if len(g) > 1 or grad[p] != 2}
    stuecke, nummern, raus, nachbarn = [], {}, {}, defaultdict(Counter)
    for nr, rs in gem.items():
        raus[nr] = []
        for r in rs:
            start = next((i for i, p in enumerate(r) if p in knoten), None)
            if start is None:  # Insel: am kleinsten Punkt beginnen und in der Mitte teilen, sonst fällt sie zusammen
                start = r.index(min(r))
                r = r[start:] + r[:start]
                teile = [r[:len(r) // 2 + 1], r[len(r) // 2:] + r[:1]]
            else:
                r = r[start:] + r[start:start + 1] if start == 0 else r[start:] + r[:start + 1]
                teile, von = [], 0
                for i in range(1, len(r)):
                    if r[i] in knoten:
                        teile.append(r[von:i + 1])
                        von = i
            ring = []
            for t in teile:
                schluessel = min(tuple(t), tuple(t[::-1]))
                if schluessel not in nummern:
                    stuecke.append(vereinfache(list(schluessel), tol))
                    nummern[schluessel] = len(stuecke)
                n = nummern[schluessel]
                ring.append(n if tuple(t) == schluessel else -n)
                for g in kanten[min(t[0], t[1]), max(t[0], t[1])]:
                    if g != nr:
                        nachbarn[nr][g] += 1
            raus[nr].append(ring)
    return stuecke, raus, nachbarn


def anteil(punkte, linien):
    """Anteil der Punkte, die in der Form liegen. Punkte derselben Zeile teilen sich die Schnittstellen."""
    reihen, treffer = defaultdict(list), 0
    for x, y in punkte:
        reihen[y].append(x)
    for y, xs in reihen.items():
        schnitt = sorted((x2 - x1) * (y - y1) / (y2 - y1) + x1 for (x1, y1), (x2, y2) in linien if (y1 > y) != (y2 > y))
        treffer += sum(bisect.bisect(schnitt, x) % 2 for x in xs)
    return treffer / max(1, len(punkte))


def raster(rs, n=16):
    """Punkte innerhalb der Form, zeilenweise bestimmt."""
    ys = [p[1] for r in rs for p in r]
    xs = [p[0] for r in rs for p in r]
    raus = []
    for i in range(n):
        y = min(ys) + (max(ys) - min(ys)) * (i + .5) / n
        schnitt = sorted(x1 + (y - y1) * (x2 - x1) / (y2 - y1) for r in rs for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]) if (y1 > y) != (y2 > y))
        for j in range(n):
            x = min(xs) + (max(xs) - min(xs)) * (j + .5) / n
            if sum(s < x for s in schnitt) % 2:
                raus.append((x, y))
    return raus


def slug(name):
    s = name.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"}))
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def main():
    heute = datetime.date.today()
    jahr = heute.year + (heute.month == 12)  # im Dezember schon der Stand mit den Fusionen des Folgejahrs
    pfad = DATEN / "gemeinden.json"
    alt = json.loads(pfad.read_text(encoding="utf-8"))["gemeinden"] if pfad.exists() else {}
    frage = """PREFIX s: <http://schema.org/> SELECT ?m ?dn WHERE { ?m a <https://schema.ld.admin.ch/Municipality>; s:isPartOf ?d . ?d s:name ?dn }"""
    bezirke = defaultdict(list)
    for z in csv.DictReader(io.StringIO(hole("https://lindas.admin.ch/query", {"query": frage}, "text/csv"))):
        if not re.match(r"Kt\.|Cant\.|Bezirksfrei|Région sans", z["dn"]):
            bezirke[int(z["m"].split("/")[-1])].append(BEZIRK_DEUTSCH.get(z["dn"], z["dn"]))

    formen = [f for f in ebene("ch.swisstopo.swissboundaries3d-gemeinde-flaeche.fill", timeInstant=jahr)
              if f["properties"].get("objektart") == 0]
    if len(formen) < 2000:
        raise SystemExit(f"swisstopo liefert für {jahr} nur {len(formen)} Gemeinden")
    alle = {}
    for f in formen:
        p = f["properties"]
        alle[p["gde_nr"]] = {"amtlich": p["gemname"], "kanton": p["kanton"], "ringe": ringe(f)}
    print(len(alle), "Gemeinden bei swisstopo")

    def dabei(nr, g):
        b = set(bezirke[nr])
        if g["kanton"] in GANZ:
            return nr not in OHNE and not b & OHNE_BEZIRK
        return g["kanton"] in ("FR", "VS") and (bool(b & MIT_BEZIRK) or g["amtlich"] in MIT_NAMEN)
    wir = {nr for nr, g in alle.items() if dabei(nr, g)}
    stuecke, umriss, nachbarn = topologie({nr: g["ringe"] for nr, g in alle.items()}, 35)

    # PLZ: Ortschaften mit mindestens 15 % der Fläche oder dem grössten Teil der Ortschaft in der Gemeinde
    plz_formen = []
    for f in ebene("ch.swisstopo-vd.ortschaftenverzeichnis_plz"):
        rs = ringe(f)
        kasten = (min(p[0] for r in rs for p in r), min(p[1] for r in rs for p in r), max(p[0] for r in rs for p in r), max(p[1] for r in rs for p in r))
        plz_formen.append((str(f["properties"]["plz"]), kasten, [k for r in rs for k in zip(r, r[1:] + r[:1])], raster(rs)))
    print(len(plz_formen), "PLZ-Gebiete")

    def plz_von(nr):
        rs = alle[nr]["ringe"]
        punkte, linien = raster(rs), [k for r in rs for k in zip(r, r[1:] + r[:1])]
        w, s = min(p[0] for r in rs for p in r), min(p[1] for r in rs for p in r)
        o, n = max(p[0] for r in rs for p in r), max(p[1] for r in rs for p in r)
        anteile = Counter()
        for plz, (kw, ks, ko, kn), kl, kp in plz_formen:
            if kw > o or ko < w or ks > n or kn < s:
                continue
            a = anteil(punkte, kl)
            b = anteil(kp, linien)
            if a >= .15 or b >= .5:
                anteile[plz] = max(anteile[plz], a, .001)
        return [p for p, _ in anteile.most_common()]

    raus, slugs = {}, {}
    for nr in sorted(wir):
        g = alle[nr]
        vorher = alt.get(str(nr), {})
        plz = plz_von(nr)
        # Bisherige Reihenfolge behalten: Dort steht die PLZ des Ortszentrums zuerst
        if set(vorher.get("plz", [])) & set(plz):
            plz = vorher["plz"] + [p for p in plz if p not in vorher["plz"]]
        if not plz:
            raise SystemExit(f"Keine PLZ für {g['amtlich']}")
        name = vorher.get("name") or re.sub(r" \([A-Z]{2}\)$", "", g["amtlich"])
        s = vorher.get("slug") or slug(g["amtlich"])
        if s in slugs or s.startswith("kanton-") or s in ("datenschutz", "impressum", "schrift", "steuern"):
            raise SystemExit(f"Adresse {s} doppelt: {g['amtlich']}, {slugs.get(s)}")
        slugs[s] = g["amtlich"]
        raus[str(nr)] = {"name": name, "amtlich": g["amtlich"], "slug": s, "kanton": g["kanton"],
                         "bezirk": vorher.get("bezirk") or vorher.get("wahlkreis") or (bezirke[nr][0] if bezirke[nr] else ""), "plz": plz,
                         "nachbarn": [str(n) for n in sorted(nachbarn[nr], key=lambda n: alle[n]["amtlich"])]}
    # Nur die Grenzen behalten, die auf einer Karte vorkommen: eigene Gemeinden und ihre Nachbarn
    noetig = wir | {n for nr in wir for n in nachbarn[nr]}
    neu, liste, umrisse = {}, [], {}
    for nr in sorted(noetig):
        umrisse[str(nr)] = [alle[nr]["amtlich"], []]
        for r in sorted(umriss[nr], key=lambda r: -flaeche([p for n in r for p in stuecke[abs(n) - 1][::1 if n > 0 else -1][:-1]])):
            ring = []
            for n in r:
                if abs(n) not in neu:
                    liste.append(stuecke[abs(n) - 1])
                    neu[abs(n)] = len(liste)
                ring.append(neu[abs(n)] if n > 0 else -neu[abs(n)])
            umrisse[str(nr)][1].append(ring)
    schreib = lambda f, o, **k: (DATEN / f).write_text(json.dumps(o, ensure_ascii=False, **k) + "\n", encoding="utf-8")
    schreib("gemeinden.json", {"quelle": "Gemeindegrenzen und PLZ: swisstopo, vereinfacht", "stand": str(jahr), "gemeinden": raus}, indent=1)
    # Koordinaten in 10-Meter-Schritten (LV95), das erste Paar absolut, danach die Schritte
    def schritte(l):
        l = [(round(x / 10), round(y / 10)) for x, y in l]
        return [z for i, p in enumerate(l) for z in ((p[0] - l[i - 1][0], p[1] - l[i - 1][1]) if i else p)]
    schreib("grenzen.json", {"stuecke": [schritte(l) for l in liste], "umrisse": umrisse}, separators=(",", ":"))
    print(len(raus), "Gemeinden:", dict(Counter(g["kanton"] for g in raus.values())))


if __name__ == "__main__":
    main()
