#!/usr/bin/env python3
"""Holt Schulen, Post, Läden und Handwerksbetriebe aus OpenStreetMap.

Schreibt je Kanton eine Datei nach daten/orte/. Die Grenzen kommen aus daten/grenzen.json.
"""
import datetime
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import bauen

DATEN = Path(__file__).parent.parent / "daten"
# Server der Schweizer OSM-Community, enthält nur die Schweiz
OVERPASS = "https://overpass.osm.ch/api/interpreter"
# Schweiz in Streifen: Eine Abfrage über alles wäre dem Server zu gross
BOXEN = ["45.8,5.9,46.45,6.85", "46.45,5.9,47.2,6.85", "45.8,6.85,46.75,8.0", "46.75,6.85,47.1,8.0", "47.1,6.8,47.9,8.0", "45.8,8.0,46.9,8.6",
         "46.9,8.0,47.3,8.6", "47.3,8.0,47.9,8.6", "45.8,8.6,46.45,10.6", "46.45,8.6,47.2,10.6", "47.2,8.6,47.9,9.2", "47.2,9.2,47.9,10.6"]
KOPF = {"User-Agent": "gemeindecheck-generator"}

KEINE_VOLKSSCHULE = re.compile(r"berufs|club migros|inlingua|conservatoi?r|conservatori|adultes|supsi|commercio|préau|superiore|professionale|di musica|supérieure|école de commerce|auto-?école|stratej|formation|fachschul|klubschul|schulsozial|international|academic|college|seminar|institut|hochschul|universit|business|musik|tanz|fahrschul|sprach|academy|akademie|weiterbildung|"
                               r"kita|spielgruppe|höhere|\bkv\b|bildungszentrum|wirtschaftss?chul|language|bbzn|campus|musée|professionnel|commerciale|mehrzweck|saal|yoga|flugschul|hundeschul|"
                               r"turnhalle|sporthalle|trakt|pavillon|schulleitung|verwaltung|altes schulhaus|ehemalig|aula\b", re.I)
# Gewerk: (OSM-Werte von craft/shop, Wörter im Namen)
GEWERKE = {
    "solar": ({"photovoltaic", "solar_installer"}, r"solar|photovolt|solaire|solare"),
    "heizung": ({"hvac", "heating_engineer"}, r"heizung|haustechnik|gebäudetechnik|wärmepump|wärmetechnik|chauffage|riscaldament"),
    "elektro": ({"electrician"}, r"\belektro(?!nik|mobil|velo|geräte)|elektriker|elektroinstall|électricité|électricien|elettric"),
    "huelle": ({"window_construction", "insulation", "roofer"}, r"fenster|bedachung|dachdecker|fassaden|isolier|toiture|fenêtres|ferblanterie|serrament|finestre"),
    "sanitaer": ({"plumber", "bathroom_furnishing"}, r"sanitär|spenglerei|badwelt|badezimmer|sanitaire|sanitari\b"),
    "malen": ({"painter", "plasterer"}, r"\bmaler|gipser|gips\b|plâtrerie|peinture|pittura|gessat"),
}
# In diesen Kantonen steht kein deutsches Wort vor dem Namen einer Schule
LATEINISCH = {"GE", "JU", "NE", "TI", "VD"}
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


def overpass(koerper, box=None):
    kopf = f"[out:json][timeout:110]{f'[bbox:{box}]' if box else ''};"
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


def wgs84(e, n):
    """Näherungsformel von swisstopo, LV95 in 10-Meter-Schritten nach Breite und Länge."""
    y, x = (e * 10 - 2600000) / 1e6, (n * 10 - 1200000) / 1e6
    lon = 2.6779094 + 4.728982 * y + .791484 * y * x + .1306 * y * x * x - .0436 * y ** 3
    lat = 16.9023892 + 3.238272 * x - .270978 * y * y - .002528 * x * x - .0447 * y * y * x - .014 * x ** 3
    return lat * 100 / 36, lon * 100 / 36


class Gemeinde:
    def __init__(self, name, ringe, zentrum):
        self.name, self.zentrum = name, zentrum
        self.linien = [(a, b) for r in ringe for a, b in zip(r, r[1:] + r[:1])]
        lat, lon = [p[0] for r in ringe for p in r], [p[1] for r in ringe for p in r]
        self.box = (min(lat), min(lon), max(lat), max(lon))

    def enthaelt(self, p):
        s, w, n, o = self.box
        return s <= p[0] <= n and w <= p[1] <= o and drin(p[0], p[1], self.linien)

    def setze_zentrum(self, orte):
        self.orte = [o for o in orte if self.enthaelt(o["pos"])]
        if self.zentrum:
            return
        kurz = re.split(r" bei | \(|-|/", self.name)[0]
        rangfolge = {"city": 0, "town": 1, "village": 2, "suburb": 3, "quarter": 4}
        if not self.orte:  # kein Ort eingetragen: Mitte der Gemeinde
            self.zentrum = ((self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2)
            return
        self.zentrum = min(self.orte, key=lambda o: (not re.match(re.escape(kurz) + r"\b", o["name"]), rangfolge[o["art"]], -o["einwohner"]))["pos"]


def adresse(t):
    a = lambda k: t.get("addr:" + k) or t.get("contact:" + k) or ""
    return ", ".join(x for x in (f'{a("street") or a("place")} {a("housenumber")}'.strip(), f'{a("postcode")} {a("city")}'.strip()) if x)


def main():
    verz = json.loads((DATEN / "gemeinden.json").read_text(encoding="utf-8"))["gemeinden"]
    worte = "[Ss]olar|[Pp]hotovolt|[Hh]eizung|[Hh]austechnik|[Gg]ebäudetechnik|[Ee]lektro|[Ff]enster|[Bb]edachung|[Ff]assaden|[Ss]anitär|[Ss]penglerei|[Mm]aler|[Gg]ips|[Ss]olaire|[Cc]hauffage|[Éé]lectricité|[Tt]oiture|[Ff]enêtres|[Ff]erblanterie|[Ss]anitaire|[Pp]lâtrerie|[Pp]einture|[Ss]olare|[Rr]iscaldament|[Ee]lettric|[Ss]errament|[Ff]inestre|[Ss]anitari|[Pp]ittura|[Gg]essat"
    # Ortszentren, soweit an der Gemeindegrenze eingetragen
    zentren, punkte = {}, {}
    for x in overpass('area["ISO3166-1"=CH]->.a;rel(area.a)[boundary=administrative][admin_level=8]["swisstopo:BFS_NUMMER"]->.r;.r out body;node(r.r:"admin_centre");out skel;'):
        if x["type"] == "node":
            punkte[x["id"]] = (x["lat"], x["lon"])
        else:
            zentren[x["tags"]["swisstopo:BFS_NUMMER"]] = next((m["ref"] for m in x["members"] if m["role"] == "admin_centre"), None)
    plaetze, roh = [], []
    for box in BOXEN:
        plaetze += overpass('node[place~"^(city|town|village|suburb|quarter)$"][name];out;', box)
        roh += overpass('(nwr[amenity~"^(school|kindergarten|post_office)$"];nwr[building=school][name];nwr[post_office=post_partner];'
                        'nwr[shop~"^(supermarket|convenience|farm|bakery|doityourself|bathroom_furnishing)$"];nwr[craft];);out tags center;', box)
        roh += overpass(f'(nwr[office][name~"{worte}"];nwr[shop][name~"{worte}"];);out tags center;', box)
        print(f"Kasten {box}: {len(roh)} Einträge bisher")

    gem = {}
    for nr, g in verz.items():
        rs = [[wgs84(*p) for p in r] for r in bauen.umriss(nr)]
        gem[nr] = Gemeinde(g["amtlich"], rs, punkte.get(zentren.get(nr)))
    orte = [{"pos": (p["lat"], p["lon"]), "name": p["tags"]["name"], "art": p["tags"]["place"],
             "einwohner": int(re.sub(r"\D", "", p["tags"].get("population", "")) or 0)} for p in plaetze]
    orte = list({(o["pos"], o["name"]): o for o in orte}.values())
    felder = defaultdict(list)  # Gitter von 0.1 Grad: welche Gemeinden dort liegen können
    for g in gem.values():
        s, w, n, o = g.box
        for a in range(int(s * 10), int(n * 10) + 1):
            for b in range(int(w * 10), int(o * 10) + 1):
                felder[a, b].append(g)
    for g in gem.values():
        g.setze_zentrum([o for o in orte if g.box[0] <= o["pos"][0] <= g.box[2]])

    alle, gesehen = [], set()
    kanton_von = {g["amtlich"]: g["kanton"] for g in verz.values()}
    for x in roh:
        osm = f'{x["type"]}/{x["id"]}'
        if osm in gesehen:
            continue
        gesehen.add(osm)
        t, c = x["tags"], x.get("center", x)
        pos = (c["lat"], c["lon"])
        wo = next((g.name for g in felder[int(pos[0] * 10), int(pos[1] * 10)] if g.enthaelt(pos)), None)
        alle.append({"kanton": kanton_von.get(wo), "t": t, "pos": pos, "osm": osm, "wo": wo, "name": " ".join(t.get("name", "").split()), "adresse": adresse(t) or wo or ""})

    post = lambda o: o["t"].get("amenity") == "post_office" and not re.search(r"dhl|my ?post|fedex|ups\b|dpd", o["name"], re.I)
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
            # Zuerst nur die Umgebung sortieren, das genügt fast immer
            um = [o for o in liste if abs(o["pos"][0] - g.zentrum[0]) < .3 and abs(o["pos"][1] - g.zentrum[1]) < .45]
            if innen or weit <= 25 or len(um) > 20:
                liste = um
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
        schulname = lambda o: mit_wort(o, "schul|kindergarten|.zentrum|[ée]cole|collège|cycle|lycée|centre|centro|istituto|palazz|scuol|asilo|gymnase|établissement", ("" if o["kanton"] in LATEINISCH else "Schulhaus") if o["name"] else "Schule")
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
            b[k] = [{f: w for f, w in {"name": o["name"], "adresse": o["adresse"], "km": o["km"]}.items() if w != ""} for o in l]
        return {"schule": schul, "post": p, "einkaufen": sorted(e, key=lambda o: o["km"]), "betriebe": b, "schule_fehlt": not s}

    ergebnis = {nr: fuer(g) for nr, g in gem.items()}
    if sum(map(len, betriebe.values())) < 1000:
        raise SystemExit("Zu wenige Betriebe, die Antwort von OpenStreetMap ist unvollständig")
    je_kanton = defaultdict(dict)
    for nr, o in ergebnis.items():
        je_kanton[verz[nr]["kanton"]][nr] = o
    (DATEN / "orte").mkdir(exist_ok=True)
    for k, o in je_kanton.items():
        zeilen = ",\n".join(f'"{nr}":{json.dumps(x, ensure_ascii=False, separators=(",", ":"))}' for nr, x in o.items())
        (DATEN / "orte" / f"{k}.json").write_text(f'{{"stand":"{datetime.date.today():%d.%m.%Y}","gemeinden":{{\n{zeilen}\n}}}}\n', encoding="utf-8")
    print(f"Orte für {len(ergebnis)} Gemeinden, Betriebe gesamt: " + ", ".join(f"{k} {len(v)}" for k, v in betriebe.items()))


if __name__ == "__main__":
    main()
