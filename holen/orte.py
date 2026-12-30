#!/usr/bin/env python3
"""Holt Schulen, Post, Läden und Handwerksbetriebe aus OpenStreetMap und die PLZ von swisstopo.

Schreibt daten/orte.json und aktualisiert die PLZ in daten/gemeinden.json.
"""
import datetime
import json
import math
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATEN = Path(__file__).parent.parent / "daten"
# Server der Schweizer OSM-Community, enthält nur die Schweiz
OVERPASS = "https://overpass.osm.ch/api/interpreter"
KANTON = "CH-LU"
BOX = "46.72,7.75,47.35,8.58"  # Kanton Luzern mit Rand
KOPF = {"User-Agent": "gemeindecheck-generator"}

KEINE_VOLKSSCHULE = re.compile(r"berufs|hochschul|universit|business|musik|tanz|fahrschul|sprach|academy|akademie|weiterbildung|"
                               r"kita|spielgruppe|höhere|\bkv\b|bildungszentrum|wirtschaftss?chul|language|bbzn|campus|mehrzweck|saal|yoga|flugschul|hundeschul|"
                               r"turnhalle|sporthalle|trakt|pavillon|schulleitung|verwaltung|altes schulhaus|ehemalig|aula\b", re.I)
# Gewerk: (OSM-Werte von craft/shop, Wörter im Namen)
GEWERKE = {
    "solar": ({"photovoltaic", "solar_installer"}, r"solar|photovolt"),
    "heizung": ({"hvac", "heating_engineer"}, r"heizung|haustechnik|gebäudetechnik|wärmepump|wärmetechnik"),
    "elektro": ({"electrician"}, r"\belektro(?!nik|mobil|velo|geräte)|elektriker|elektroinstall"),
    "huelle": ({"window_construction", "insulation", "roofer"}, r"fenster|bedachung|dachdecker|fassaden|isolier"),
    "sanitaer": ({"plumber", "bathroom_furnishing"}, r"sanitär|spenglerei|badwelt|badezimmer"),
    "malen": ({"painter", "plasterer"}, r"\bmaler|gipser|gips\b"),
}
KEIN_BETRIEB = re.compile(r"solarium|kunstmaler|solarpark|solaranlage|akustik|elektro-stoffe|haarfenster|schau ?ins ?fenster|schaufenster|ablauf|auto-?elektro|grosshandel|^malerei$", re.I)
# Elektriker sind auch für Solaranlagen eine gute erste Adresse, Sanitär oft auch für Heizungen
ERSATZ = {"solar": "elektro", "heizung": "sanitaer"}


def hole(url, daten=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(daten).encode() if daten else None, headers=KOPF)
    for warte in (20, 60, None):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except (OSError, ValueError) as f:  # Netzfehler oder keine JSON-Antwort, weil der Server ausgelastet ist
            if warte is None:
                raise
            print(f"Neuer Versuch in {warte} s: {f}")
            time.sleep(warte)


def overpass(koerper, box=True):
    kopf = f"[out:json][timeout:110]{f'[bbox:{BOX}]' if box else ''};"
    antwort = hole(OVERPASS, {"data": kopf + koerper})
    if antwort.get("remark"):
        raise SystemExit("Overpass: " + antwort["remark"])
    return antwort["elements"]


def drin(lat, lon, linien):
    """Gerade-ungerade-Regel über alle Grenzstücke. Die Reihenfolge der Stücke spielt keine Rolle."""
    innen = False
    for a, b in linien:
        if (a[0] > lat) != (b[0] > lat) and lon < (b[1] - a[1]) * (lat - a[0]) / (b[0] - a[0]) + a[1]:
            innen = not innen
    return innen


def km(a, b):
    x = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371 * math.hypot(x, math.radians(b[0] - a[0]))


class Gemeinde:
    def __init__(self, rel, name):
        self.name = name
        self.linien, self.zentrum = [], None
        for m in rel["members"]:
            if m["type"] == "way":
                pkt = [(p["lat"], p["lon"]) for p in m["geometry"]]
                self.linien += zip(pkt, pkt[1:])
            elif m["type"] == "node" and m["role"] == "admin_centre":
                self.zentrum = (m["lat"], m["lon"])
        b = rel["bounds"]
        self.box = (b["minlat"], b["minlon"], b["maxlat"], b["maxlon"])

    def enthaelt(self, p):
        s, w, n, o = self.box
        return s <= p[0] <= n and w <= p[1] <= o and drin(p[0], p[1], self.linien)

    def setze_zentrum(self, orte):
        self.orte = [o for o in orte if self.enthaelt(o["pos"])]
        if self.zentrum:
            return
        kurz = re.split(r" bei |-", self.name)[0]
        rangfolge = {"city": 0, "town": 1, "village": 2, "suburb": 3, "quarter": 4}
        if not self.orte:
            raise SystemExit(f"Kein Ortszentrum für {self.name}")
        self.zentrum = min(self.orte, key=lambda o: (not re.match(re.escape(kurz) + r"\b", o["name"]), rangfolge[o["art"]], -o["einwohner"]))["pos"]


def plz_von(g):
    s, w, n, o = g.box
    url = "https://api3.geo.admin.ch/rest/services/api/MapServer/identify?" + urllib.parse.urlencode({
        "layers": "all:ch.swisstopo-vd.ortschaftenverzeichnis_plz", "geometryType": "esriGeometryEnvelope",
        "geometry": f"{w},{s},{o},{n}", "tolerance": 0, "sr": 4326, "returnGeometry": "true", "geometryFormat": "geojson",
        "mapExtent": "0,0,0,0", "imageDisplay": "0,0,0", "limit": 100})
    raster = [(s + (n - s) * (i + .5) / 25, w + (o - w) * (j + .5) / 25) for i in range(25) for j in range(25)]
    raster = [p for p in raster if g.enthaelt(p)]
    treffer = {}
    for f in hole(url)["results"]:
        geo = f["geometry"]
        polys = geo["coordinates"] if geo["type"] == "MultiPolygon" else [geo["coordinates"]]
        linien = [((a[1], a[0]), (b[1], b[0])) for poly in polys for ring in poly for a, b in zip(ring, ring[1:])]
        anteil = sum(drin(*p, linien) for p in raster) / len(raster)
        mitte = drin(*g.zentrum, linien)
        ort = any(drin(*x["pos"], linien) for x in g.orte)
        if mitte or ort or anteil >= .15:
            plz = str(f["properties"]["plz"])
            treffer[plz] = max(treffer.get(plz, (False, 0)), (mitte, anteil))
    if not any(m for m, _ in treffer.values()):
        raise SystemExit(f"Keine PLZ am Ortszentrum von {g.name}")
    return sorted(treffer, key=lambda p: (not treffer[p][0], -treffer[p][1]))


def adresse(t):
    a = lambda k: t.get("addr:" + k) or t.get("contact:" + k) or ""
    return ", ".join(x for x in (f'{a("street") or a("place")} {a("housenumber")}'.strip(), f'{a("postcode")} {a("city")}'.strip()) if x)


def webseite(t):
    w = (t.get("website") or t.get("contact:website") or "").split(";")[0].strip()
    if w and "://" not in w:
        w = "https://" + w
    return w if re.match(r"https?://[^\s\"'<>]+$", w) else ""


def mail(t):
    m = (t.get("email") or t.get("contact:email") or "").split(";")[0].strip()
    return m if re.fullmatch(r"[^@\s;,?&]+@[^@\s;,?&]+", m) else ""


def main():
    verz = json.loads((DATEN / "gemeinden.json").read_text(encoding="utf-8"))
    namen = {nr: g["name"] for nr, g in verz["gemeinden"].items()}
    worte = "[Ss]olar|[Pp]hotovolt|[Hh]eizung|[Hh]austechnik|[Gg]ebäudetechnik|[Ee]lektro|[Ff]enster|[Bb]edachung|[Ff]assaden|[Ss]anitär|[Ss]penglerei|[Mm]aler|[Gg]ips"
    grenzen = overpass(f'area["ISO3166-2"="{KANTON}"]->.a;rel(area.a)[boundary=administrative][admin_level=8];out body geom;', box=False)
    plaetze = overpass('node[place~"^(city|town|village|suburb|quarter)$"][name];out;')
    roh = overpass('(nwr[amenity~"^(school|kindergarten|post_office)$"];nwr[building=school][name];nwr[post_office=post_partner];'
                   'nwr[shop~"^(supermarket|convenience|farm|bakery|doityourself|bathroom_furnishing)$"];nwr[craft];);out tags center;')
    roh += overpass(f'(nwr[office][name~"{worte}"];nwr[shop][name~"{worte}"];);out tags center;')

    gem = {r["tags"].get("swisstopo:BFS_NUMMER"): r for r in grenzen}
    fehlt = [n for nr, n in namen.items() if nr not in gem]
    if fehlt:
        raise SystemExit("Keine Grenze in OpenStreetMap für: " + ", ".join(fehlt))
    gem = {nr: Gemeinde(gem[nr], n) for nr, n in namen.items()}
    orte = [{"pos": (p["lat"], p["lon"]), "name": p["tags"]["name"], "art": p["tags"]["place"],
             "einwohner": int(re.sub(r"\D", "", p["tags"].get("population", "")) or 0)} for p in plaetze]
    for g in gem.values():
        g.setze_zentrum(orte)

    alle, gesehen = [], set()
    for x in roh:
        osm = f'{x["type"]}/{x["id"]}'
        if osm in gesehen:
            continue
        gesehen.add(osm)
        t, c = x["tags"], x.get("center", x)
        pos = (c["lat"], c["lon"])
        wo = next((g.name for g in gem.values() if g.enthaelt(pos)), None)
        alle.append({"t": t, "pos": pos, "osm": osm, "wo": wo, "name": " ".join(t.get("name", "").split()), "adresse": adresse(t) or wo or ""})

    post = lambda o: o["t"].get("amenity") == "post_office"
    partner = lambda o: o["t"].get("post_office") == "post_partner" or (post(o) and re.search("agentur|partner|volg|spar", o["name"], re.I))
    def schule(o):
        t = o["t"]
        return (t.get("amenity") == "school" or (t.get("building") == "school" and "amenity" not in t) or (t.get("amenity") == "kindergarten" and "kindergarten" in o["name"].lower())) and not KEINE_VOLKSSCHULE.search(o["name"])
    marke = lambda o, m: o["t"].get("shop") == "supermarket" and re.match(rf"{m}\b(?! ?(pronto|lino))", o["t"].get("brand") or o["name"], re.I)
    laden = lambda o: o["t"].get("shop") in ("supermarket", "convenience") and o["name"]

    schulen = [o for o in alle if schule(o)]
    filialen = [o for o in alle if post(o) and not partner(o)]
    agenturen = [o for o in alle if partner(o)]
    laeden = [o for o in alle if laden(o)]
    baeckereien = [o for o in alle if o["t"].get("shop") == "bakery" and o["name"]]
    hoflaeden = [o for o in alle if o["t"].get("shop") == "farm"]
    ketten = {"Nächster Coop": [o for o in alle if marke(o, "coop")], "Nächste Migros": [o for o in alle if marke(o, "migros")],
              "Nächster Baumarkt": [o for o in alle if o["t"].get("shop") == "doityourself" and o["name"] and not re.search("hilti|debrunner", o["name"], re.I)]}
    betriebe = {}
    for k, (werte, muster) in GEWERKE.items():
        betriebe[k] = [o for o in alle if o["name"] and not KEIN_BETRIEB.search(o["name"]) and
                       (set((o["t"].get("craft", "") + ";" + o["t"].get("shop", "")).split(";")) & werte or
                        (("craft" in o["t"] or "office" in o["t"] or "shop" in o["t"]) and re.search(muster, o["name"], re.I)))]

    def fuer(g):
        def nah(liste, n, innen=None, weit=99):
            raus, titel = [], set()
            for o in sorted(liste, key=lambda o: km(g.zentrum, o["pos"])):
                if len(raus) == n:
                    break
                d = km(g.zentrum, o["pos"])
                if d > weit or (innen is not None and (o["wo"] == g.name) != innen) or (o["name"] and o["name"] in titel):
                    continue
                titel.add(o["name"])
                raus.append(o | {"km": round(d, 1)})
            return raus
        zeile = lambda o, titel: {"titel": titel, "adresse": o["adresse"], "km": o["km"], "osm": o["osm"]}
        s = nah([o for o in schulen if o["name"]], 6, True) or nah(schulen, 1, True)
        mit_wort = lambda o, muster, wort: o["name"] if re.search(muster, o["name"], re.I) else f'{wort} {o["name"]}'.strip()
        schulname = lambda o: mit_wort(o, "schul|kindergarten|.zentrum", "Schulhaus" if o["name"] else "Schule")
        schul = [zeile(o, schulname(o)) for o in s]
        if not s:
            schul = [zeile(o, "Nächste erfasste Schule: " + schulname(o)) for o in nah([o for o in schulen if o["name"]], 1)]
        f = nah(filialen, 3, True)
        p = [zeile(o, mit_wort(o, "post", "Post")) for o in f]
        p += [zeile(o, "Postagentur" + (f': {o["name"]}' if o["name"] else "")) for o in nah(agenturen, 3, True)]
        if not f:
            p += [zeile(o, "Nächste Post") for o in nah(filialen, 1)]
        innen = nah(laeden, 5, True)
        e = [zeile(o, o["name"]) for o in innen] + [zeile(o, o["name"]) for o in nah(baeckereien, 2, True)]
        e += [zeile(o, o["name"] if re.search("laden|hof", o["name"], re.I) else f'Hofladen {o["name"]}'.strip()) for o in nah(hoflaeden, 1, None, 5)]
        for titel, liste in ketten.items():
            for o in nah(liste, 1):
                if o["osm"] not in {x["osm"] for x in e}:
                    e.append(zeile(o, titel + ("" if titel != "Nächster Baumarkt" else f': {o["name"]}')))
        b = {}
        for k in GEWERKE:
            l = nah(betriebe[k], 6, None, 25)
            if k in ERSATZ and len(l) < 6:
                da = {o["osm"] for o in l}
                l += [o for o in nah(betriebe[ERSATZ[k]], 6, None, 25) if o["osm"] not in da][:6 - len(l)]
                l.sort(key=lambda o: o["km"])
            b[k] = [{f: w for f, w in {
                "name": o["name"], "adresse": o["adresse"], "km": o["km"], "web": webseite(o["t"]),
                "mail": mail(o["t"]),
                "tel": (o["t"].get("phone") or o["t"].get("contact:phone") or "").split(";")[0].strip()}.items() if w != ""} for o in l]
        return {"schule": schul, "post": p, "einkaufen": sorted(e, key=lambda o: o["km"]), "betriebe": b, "schule_fehlt": not s}

    ergebnis = {nr: fuer(g) for nr, g in gem.items()}
    with ThreadPoolExecutor(4) as pool:
        for nr, plz in zip(gem, pool.map(plz_von, gem.values())):
            verz["gemeinden"][nr]["plz"] = plz
    schreib = lambda f, o: (DATEN / f).write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    schreib("orte.json", {"stand": datetime.date.today().strftime("%d.%m.%Y"), "gemeinden": ergebnis})
    schreib("gemeinden.json", verz)
    print(f"Orte für {len(ergebnis)} Gemeinden, Betriebe gesamt: " + ", ".join(f"{k} {len(v)}" for k, v in betriebe.items()))


if __name__ == "__main__":
    main()
