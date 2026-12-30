#!/usr/bin/env python3
"""Baut aus daten/ und seite/ die fertige Webseite in dist/. Braucht nur Python."""
import datetime
import functools
import hashlib
import html
import json
import re
import shutil
import statistics
from pathlib import Path
from urllib.parse import quote

HIER = Path(__file__).parent
DIST = HIER / "dist"
HEUTE = datetime.date.today()

# Verbrauchsprofile der ElCom, zwischen ihnen rechnet der Stromrechner linear
STUFEN = {"H1": 1600, "H2": 2500, "H4": 4500, "H7": 13000}

GEWERKE = [
    ("solar", "Solaranlage oder Balkonkraftwerk"),
    ("heizung", "Heizung ersetzen"),
    ("elektro", "Elektroinstallation"),
    ("huelle", "Fenster und Dämmung"),
    ("sanitaer", "Bad und Sanitär"),
    ("malen", "Malen und Gipsen"),
]


KANTONE = {"AG": "Aargau", "AR": "Appenzell Ausserrhoden", "AI": "Appenzell Innerrhoden", "BL": "Basel-Landschaft", "BS": "Basel-Stadt",
           "BE": "Bern", "FR": "Freiburg", "GE": "Genf", "GL": "Glarus", "GR": "Graubünden", "JU": "Jura", "LU": "Luzern", "NE": "Neuenburg",
           "NW": "Nidwalden", "OW": "Obwalden", "SH": "Schaffhausen", "SZ": "Schwyz", "SO": "Solothurn", "SG": "St. Gallen", "TI": "Tessin",
           "TG": "Thurgau", "UR": "Uri", "VD": "Waadt", "VS": "Wallis", "ZG": "Zug", "ZH": "Zürich"}
# Hier spricht man Französisch oder Italienisch: Offerten über die Partnerfirma gibt es vorerst nicht
OHNE_OFFERTEN = {"GE", "JU", "NE", "TI", "VD",  # ganze Kantone, danach Bezirke und einzelne Gemeinden
                 "Berner Jura", "Moësa", "La Broye", "La Glâne", "La Sarine", "La Veveyse", "Conthey", "Entremont", "Hérens", "Martigny", "Monthey",
                 "Saint-Maurice", "Sierre", "Sion", "Brusio", "Poschiavo", "Bregaglia"}
# Freiburger Bezirke See und Greyerz: nur diese Gemeinden sind deutschsprachig
DEUTSCH_FR = {"Jaun", "Fräschels", "Greng", "Gurmels", "Kerzers", "Kleinbösingen", "Meyriez", "Muntelier", "Murten", "Ried bei Kerzers"}


def mit_offerten(g):
    if g["kanton"] == "FR" and g["bezirk"] in ("See", "Greyerz"):
        return g["amtlich"] in DEUTSCH_FR
    return not OHNE_OFFERTEN & {g["kanton"], g["bezirk"], g["amtlich"]}


def kanton_slug(k):
    return "kanton-" + KANTONE[k].lower().replace("ü", "ue").replace(". ", "-").replace(" ", "-")


def lade(name, ersatz=None):
    pfad = HIER / "daten" / name
    if not pfad.exists() and ersatz is not None:
        return ersatz
    return json.loads(pfad.read_text(encoding="utf-8"))


e = html.escape


def zahl(n):
    return f"{n:,}".replace(",", "’")


def und(namen):
    return namen[0] if len(namen) == 1 else ", ".join(namen[:-1]) + " und " + namen[-1]


def rang(werte, nr):
    """Rang 1 ist der tiefste Wert, gleiche Werte teilen sich den Rang."""
    return 1 + sum(w < werte[nr] for w in werte.values())


def balken(zeilen):
    top = max(w for _, w, _ in zeilen)
    return '<div class="cmp">' + "".join(
        f'<div class="row{" me" if ich else ""}"><span>{e(n)}</span>'
        f'<i style="width:{w / top * 100:.1f}%"></i><b class="num">{w:.2f}</b></div>'
        for n, w, ich in zeilen) + "</div>"


@functools.lru_cache(maxsize=None)
def stueck(i, grob):
    """Ein Grenzstück als Punkte in 10-Meter-Schritten (LV95), auf Wunsch weiter vereinfacht."""
    werte, pkt = lade_grenzen()["stuecke"][i], []
    for a, b in zip(werte[::2], werte[1::2]):
        pkt.append((pkt[-1][0] + a, pkt[-1][1] + b) if pkt else (a, b))
    if not grob:
        return pkt
    behalten, stapel = {0, len(pkt) - 1}, [(0, len(pkt) - 1)]
    while stapel:
        a, b = stapel.pop()
        (x1, y1), (x2, y2) = pkt[a], pkt[b]
        lang = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** .5
        weit, wo = max(((abs((x2 - x1) * (y1 - pkt[i][1]) - (x1 - pkt[i][0]) * (y2 - y1)) / lang if lang else
                         ((pkt[i][0] - x1) ** 2 + (pkt[i][1] - y1) ** 2) ** .5), i) for i in range(a + 1, b)) if b > a + 1 else (0, 0)
        if weit > grob:
            behalten.add(wo)
            stapel += [(a, wo), (wo, b)]
    return [pkt[i] for i in sorted(behalten)]


@functools.lru_cache(maxsize=None)
def lade_grenzen():
    return lade("grenzen.json")


def umriss(nr, grob=0):
    """Ringe einer Gemeinde. Gemeinsame Grenzstücke sind für beide Nachbarn dieselben, darum bleibt keine Lücke."""
    ringe = []
    for r in lade_grenzen()["umrisse"][nr][1]:
        ring = []
        for n in r:
            t = stueck(abs(n) - 1, grob)
            ring += t[:-1] if n > 0 else t[:0:-1]
        if len(ring) > 2:
            ringe.append(ring)
    return ringe


VOKALE = "aeiouyäöüéèà"
ENDUNGEN = re.compile(r"(wil|wiler|dorf|berg|hausen|husen|thur|bach|münster|feld|felden|burg|stein|matt|wald|walden|heim|brugg|brücke|"
                      r"hofen|ried|kirch|see|tal|thal|acker|egg|moos|statt|stetten|buch|büren|bühl|zell|schwand|schwanden|rüti|berge|brunnen|wangen|boden|marbach)$")


# Zeichenbreiten der Schrift IBM Plex Sans 600 in Tausendsteln der Schriftgrösse
BREITE = {" ": 236, "'": 260, "’": 260, "(": 337, ")": 337, "-": 402, ".": 299, "/": 437, "A": 672, "B": 663, "C": 642, "D": 689, "E": 600, "F": 577, "G": 712,
          "H": 719, "I": 423, "J": 545, "K": 678, "L": 521, "M": 817, "N": 719, "O": 712, "P": 641, "Q": 712, "R": 664, "S": 611, "T": 580, "U": 689, "V": 638,
          "W": 949, "Z": 599, "a": 559, "b": 600, "c": 513, "d": 600, "e": 558, "f": 350, "g": 545, "h": 588, "i": 275, "j": 275, "k": 562, "l": 294, "m": 888,
          "n": 588, "o": 563, "p": 600, "q": 600, "r": 393, "s": 499, "t": 374, "u": 588, "v": 524, "w": 819, "x": 544, "y": 524, "z": 502}


def breite(text):
    return sum(BREITE.get(z, 580) for z in text) / 1000


def trenne(wort):
    """Ein Wort mit genau einem Trennstrich auf zwei Zeilen."""
    klein = wort.lower()
    if m := re.match(r"(unter|ober|nieder)(?=[^n].{3})", klein):
        i = m.end()
    elif re.search(r"[^aeiouäöü]in(gen)$|i(kon|ken)$", klein) and len(klein) > 6:
        i = len(wort) - 3
    elif (m := ENDUNGEN.search(klein)) and m.start() >= 3 and any(v in klein[:m.start()] for v in VOKALE):
        i = m.start()
    else:
        # Vor einem Mitlaut trennen, dem ein Selbstlaut folgt, nie in ch, ck, th, ph
        wahl = [i for i in range(3, len(wort) - 2) if klein[i] not in VOKALE and klein[i + 1] in VOKALE
                and klein[i - 1:i + 1] not in ("ch", "ck", "th", "ph") and any(v in klein[:i] for v in VOKALE)]
        if not wahl:
            return []
        i = min(wahl, key=lambda i: abs(i - len(wort) / 2))
    return [(wort[:i] + "-", wort[i:])]


@functools.lru_cache(maxsize=None)
def fassungen(name):
    """Schreibweisen in der Reihenfolge, in der sie versucht werden: ganz, umgebrochen, abgekürzt."""
    teile = [t for t in re.split(r"(?<=[-/])| ", name) if t]
    if len(teile) > 1:  # mehrere Wörter: bis zu eine Zeile pro Wort, ohne Trennstrich
        verbinde = lambda l: functools.reduce(lambda a, b: a + b if a[-1] in "-/" else a + " " + b, l)
        umbruch = []
        for schnitte in sorted(range(1, 2 ** (len(teile) - 1)), key=lambda n: bin(n).count("1")):
            zeile, z = [[teile[0]]], []
            for i, t in enumerate(teile[1:]):
                if schnitte >> i & 1:
                    zeile.append([t])
                else:
                    zeile[-1].append(t)
            umbruch.append(tuple(verbinde(l) for l in zeile))
        umbruch.sort(key=lambda z: (len(z), max(map(breite, z))))
    else:
        umbruch = trenne(name)
    kurz, erstes = [], teile[0].rstrip("-/")
    if erstes in ("La", "Le", "Les", "Clos", "Val"):  # «La» allein sagt nichts, darum das nächste Wort kürzen
        kurz = [erstes[0] + ". " + teile[-1]]
        erstes = teile[-1]
    elif len(teile) > 1 and " " in name:
        kurz.append(erstes + " " + " ".join(t.strip("()")[0] + "." for t in teile[1:]))
        kurz.append(erstes)
    elif m := re.match(r"(Unter|Ober|Nieder)(?=[^n].{3})", name):
        kurz.append(name[0] + "’" + name[m.end():])
    kurz += [erstes[:n] + "." for n in range(len(erstes) - 2, 2, -1) if erstes[n - 1].lower() not in VOKALE]
    return [(name,)], umbruch, [(k,) for k in kurz]


def flaechenmitte(rs):
    r = max(rs, key=lambda r: abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1]))))
    f = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1])) or 1
    return tuple(sum((a[i] + b[i]) * (a[0] * b[1] - b[0] * a[1]) for a, b in zip(r, r[1:] + r[:1])) / (3 * f) for i in (0, 1))


class Platz:
    """Sucht in einer Form die Stelle für den Namen: möglichst in der Mitte, sonst so nah daran wie möglich."""
    def __init__(self, rs, kasten):
        self.kanten = [(a, b) if a[1] < b[1] else (b, a) for r in rs for a, b in zip(r, r[1:] + r[:1]) if a[1] != b[1]]
        self.kasten, self.mitte, self.merke = kasten, flaechenmitte(rs), {}
        self.oben = max(kasten[1], min(k[0][1] for k in self.kanten))
        self.unten = min(kasten[3], max(k[1][1] for k in self.kanten))

    def strecken(self, y):
        y = round(y, 1)
        if y not in self.merke:
            xs = sorted(x1 + (y - y1) * (x2 - x1) / (y2 - y1) for (x1, y1), (x2, y2) in self.kanten if y1 <= y < y2)
            self.merke[y] = [(max(a, self.kasten[0]), min(b, self.kasten[2])) for a, b in zip(xs[::2], xs[1::2])]
        return self.merke[y]

    def stelle(self, z, gr):
        halb, weit = (.5 + (len(z) - 1) * .5) * gr, (max(map(breite, z)) + .5) * gr
        if self.unten - self.oben < 2 * halb:
            return None
        n = max(2, round(2 * halb / (.35 * gr)))
        versatz = [-halb + 2 * halb * i / n for i in range(n + 1)]
        beste, mx, my = None, *self.mitte
        reihen = max(1, int((self.unten - self.oben - 2 * halb) / (gr / 4)))
        # Reihen von der Mitte nach aussen, damit bald abgebrochen werden kann
        for y in sorted({min(max(my, self.oben + halb), self.unten - halb), *(self.oben + halb + (self.unten - self.oben - 2 * halb) * i / reihen for i in range(reihen + 1))}, key=lambda y: abs(y - my)):
            if beste and abs(y - my) >= beste[0]:
                break
            for l, r in self.strecken(y):
                for h in versatz:
                    if r - l < weit:
                        break
                    l, r = max(((max(l, a), min(r, b)) for a, b in self.strecken(y + h)), key=lambda t: t[1] - t[0], default=(0, 0))
                if r - l >= weit:
                    x = min(max(mx, l + weit / 2), r - weit / 2)
                    d = ((x - mx) ** 2 + (y - my) ** 2) ** .5
                    if not beste or d < beste[0]:
                        beste = (d, x, y, z)
        return beste

    def name(self, name, gr):
        for gruppe in fassungen(name):
            for z in gruppe:
                if s := self.stelle(z, gr):
                    return s
        return None


def zeilen_svg(z, x):
    if len(z) == 1:
        return e(z[0])
    return "".join(f'<tspan x="{x}" dy="{-(len(z) - 1) / 2 if i == 0 else 1:g}em">{e(t)}</tspan>' for i, t in enumerate(z))


def schrift(stelle, mehr=""):
    _, x, y, z = stelle
    return f'<text{mehr} x="{x:.1f}" y="{y:.1f}">{zeilen_svg(z, f"{x:.1f}")}</text>'


def pfad(rs):
    return "".join("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in r) + "Z" for r in rs)


def abbildung(rs_liste, breite, hoehe=None, rand=2):
    """Umrechnung von Landeskoordinaten auf die Karte."""
    xs, ys = [p[0] for rs in rs_liste for r in rs for p in r], [p[1] for rs in rs_liste for r in rs for p in r]
    w, o, s, n = min(xs), max(xs), min(ys), max(ys)
    k = (breite - 2 * rand) / (o - w)
    if hoehe:
        k = min(k, (hoehe - 2 * rand) / (n - s))
    dx = (breite - k * (o - w)) / 2
    dy = (hoehe - k * (n - s)) / 2 if hoehe else rand
    return (lambda rs: [[(k * (x - w) + dx, k * (n - y) + dy) for x, y in r] for r in rs]), k * (n - s) + 2 * dy


def karte(nr, gem):
    """Die Gemeinde in der Mitte, die Nachbarn rundherum angeschnitten."""
    eigen = umriss(nr)
    um, _ = abbildung([eigen], 400, 400, 85)
    flaechen, texte, ohne = [], [], []
    for n in gem[nr]["nachbarn"] + [nr]:
        rs = um(umriss(n, 0 if n == nr else 3))
        name = gem[n]["name"] if n in gem else re.sub(r" \([A-Z]{2}\)$", "", lade_grenzen()["umrisse"][n][0])
        # Auf den Ausschnitt mit etwas Rand begrenzen, sonst schleppt jede Karte ganze Nachbarn mit
        form = f'<path d="{pfad(beschneide(rs))}"><title>{e(name)}</title></path>'
        if n == nr:
            flaechen.append(form.replace("<path", '<path class="me"'))
        elif n in gem:
            flaechen.append(f'<a href="../{gem[n]["slug"]}/" aria-label="{e(name)}">{form}</a>')
        else:
            flaechen.append(form)
        if (sicht := beschneide(rs, 0, 400)) and (t := Platz(sicht, (4, 4, 396, 396)).name(name, 13)):
            texte.append(schrift(t, ' class="me"' if n == nr else ""))
        elif n != nr:
            ohne.append(name)
    return (f'<svg viewBox="0 0 400 400" font-size="13" role="group" aria-label="Karte: {e(gem[nr]["name"])} mit den angrenzenden Gemeinden">'
            + "".join(flaechen) + "".join(texte) + "</svg>"), ohne


def beschneide(rs, a=-20, b=420):
    """Schneidet Ringe auf ein Quadrat zu (Sutherland-Hodgman)."""
    raus = []
    for r in rs:
        for achse, grenze, innen in ((0, a, 1), (0, b, -1), (1, a, 1), (1, b, -1)):
            neu = []
            for p, q in zip(r, r[1:] + r[:1]):
                ip, iq = (p[achse] - grenze) * innen >= 0, (q[achse] - grenze) * innen >= 0
                if ip:
                    neu.append(p)
                if ip != iq:
                    t = (grenze - p[achse]) / (q[achse] - p[achse])
                    neu.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
            r = neu
            if not r:
                break
        if len(r) > 2:
            raus.append(r)
    return raus


# Schrift: 11 Bildpunkte, näher gezoomt bis 16. Dieselbe Formel steht in site.js.
# Vergrösserungen, für die die Namen einzeln gesetzt werden (Bildpunkte pro Einheit der Karte)
STUFEN_KARTE = (.4, .55, .75, .95, 1.3, 1.8, 2.5, 3.5, 5, 7, 10)


def kantonskarte(kanton, gem):
    nummern = [nr for nr, g in gem.items() if g["kanton"] == kanton]
    fein = {nr: umriss(nr) for nr in nummern}
    alle = [p for rs in fein.values() for r in rs for p in r]
    b, h = max(p[0] for p in alle) - min(p[0] for p in alle), max(p[1] for p in alle) - min(p[1] for p in alle)
    weite = min(800, 900 * b / h)  # hohe Kantone schmaler, damit die Karte auf den Bildschirm passt
    um, hoehe = abbildung(fein.values(), weite)
    grob = b / weite * .6  # Punkte unter etwa einem halben Bildpunkt weglassen
    flaechen, texte = [], []
    for nr in nummern:
        g = gem[nr]
        rs = um(umriss(nr, grob)) or um(fein[nr])
        flaechen.append(f'<a href="../{g["slug"]}/" aria-label="{e(g["name"])}"><path d="{pfad(rs)}"><title>{e(g["name"])}</title></path></a>')
        # Alle Namen sind auf dem Bildschirm gleich gross. Pro Vergrösserung steht hier die passende Fassung und Stelle
        platz, stufen, vorher = Platz(rs, (2, 2, weite - 2, hoehe - 2)), [], None
        for s in STUFEN_KARTE:
            t = platz.name(g["name"], min(16, max(11, 9.3 + 1.7 * s)) / s)
            if s == STUFEN_KARTE[-1] and not t:
                t = (0, *platz.mitte, (g["name"],))
            if t and (not vorher or t[3] != vorher[3] or abs(t[1] - vorher[1]) + abs(t[2] - vorher[2]) > 6 / s):
                stufen.append((s, t))
                vorher = t
        werte = ";".join(f'{s:g},{t[1]:.1f},{t[2]:.1f},{"|".join(t[3])}' for s, t in stufen)
        jetzt = [t for s, t in stufen if s < 1]
        texte.append(schrift(jetzt[-1], f' data-l="{e(werte)}"') if jetzt else f'<text data-l="{e(werte)}"></text>')
    return (f'<svg viewBox="0 0 {weite:.0f} {hoehe:.0f}" role="group" aria-label="Karte der Gemeinden im Kanton {KANTONE[kanton]}">'
            + "".join(flaechen) + "".join(texte) + "</svg>")


def ort_zeile(o):
    adresse = f'{e(o["adresse"])} · ' if o.get("adresse") else ""
    return (f'<div class="shop"><strong>{e(o["titel"])}</strong><span class="km num">{o["km"]:.1f} km</span>'
            f'<span class="ad">{adresse}<a href="https://www.openstreetmap.org/{e(o["osm"])}">Karte</a></span></div>')


def orte_block(g, orte, zusatz):
    if not orte:
        zeilen = "".join(
            f'<div class="shop"><strong>{t}</strong><span class="km"><a href="https://www.google.com/maps/search/'
            f'{quote(s + " " + g["name"] + " LU")}">Google Maps</a></span></div>'
            for t, s in [("Schulen", "Schule"), ("Post", "Post"), ("Migros", "Migros"), ("Coop", "Coop"), ("Baumarkt", "Baumarkt")])
        return ('<h2>Schule, Post und Einkaufen</h2><p>Für diese Gemeinde noch nicht erfasst. Direkt auf der Karte suchen:</p>'
                f'<div class="shops">{zeilen}</div>')
    teile = []
    for schluessel, titel in [("schule", "Schule"), ("post", "Post"), ("einkaufen", "Einkaufen")]:
        if orte[schluessel]:
            teile.append(f'<h2>{titel}</h2><div class="shops">{"".join(map(ort_zeile, orte[schluessel]))}</div>')
        if schluessel == "schule" and orte["schule_fehlt"]:
            teile.append(f'<p class="mute cap">Für {e(g["name"])} selbst ist in OpenStreetMap keine Schule eingetragen. Auskunft gibt die Gemeinde.</p>')
        if schluessel == "schule" and zusatz.get("schule"):
            teile.append(f'<p class="mute cap">{e(zusatz["schule"])}</p>')
    teile.append('<p class="mute cap">Gezeigt sind die nächsten Einträge, Distanzen in Luftlinie ab Ortszentrum. Angaben aus OpenStreetMap, sie können unvollständig sein.</p>')
    return "".join(teile)


def anlaesse_block(zusatz):
    kommend = [a for a in zusatz.get("anlaesse", []) if a[0] >= HEUTE.isoformat()]
    if not kommend:
        return ""
    zeilen = "".join(
        f'<div class="ev" data-datum="{d}"><span class="num">{d[8:]}.{d[5:7]}.{d[:4]}</span><span>{e(t)}<small>{e(o)}</small></span></div>'
        for d, t, o in kommend)
    return (f'<div id="anlaesse"><h2>Veranstaltungen</h2><div class="shops">{zeilen}</div>'
            f'<p class="mute cap"><a href="{e(zusatz["anlaesse_url"])}">Alle Anlässe</a></p></div>')


def link_liste(paare):
    return ", ".join(f'<a href="{e(u)}">{e(t)}</a>' for t, u in paare)


def kontakt(p):
    return (f'{e(p["name"])}, {e(p["adresse"])}<br><a href="mailto:{e(p["mail"])}">{e(p["mail"])}</a> · '
            f'<a href="tel:{e(p["tel"].replace(" ", ""))}">{e(p["tel"])}</a> · <a href="{e(p["web"])}">{e(p["web"].split("//")[1])}</a>')


@functools.lru_cache(maxsize=None)
def fassung(datei):
    """Prüfsumme an der Adresse, damit Browser nach einer Änderung nicht die alte Datei aus dem Zwischenspeicher nehmen."""
    return hashlib.sha256((HIER / "seite" / datei).read_bytes()).hexdigest()[:8]


def suchfeld(klasse, label=""):
    return (f'<form class="find{klasse}" id="findform">{label}<input id="gsuche" list="gliste" placeholder="Gemeinde oder PLZ" aria-label="Gemeinde oder PLZ" autocomplete="off">'
            '<datalist id="gliste"></datalist><button type="submit">Suchen</button></form>\n<p class="mute" id="findmsg" role="status" hidden></p>')


class Seite:
    def __init__(self):
        self.konf = lade("seite.json")
        self.verz = lade("gemeinden.json")
        self.gem = self.verz["gemeinden"]
        self.strom = lade("strom.json")
        self.steuern = lade("steuern.json")
        self.foerder = lade("foerderung.json")
        dateien = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((HIER / "daten" / "orte").glob("*.json"))]
        self.orte = {nr: o for d in dateien for nr, o in d["gemeinden"].items()}
        self.orte_stand = min((d["stand"] for d in dateien), key=lambda t: t[6:] + t[3:5] + t[:2], default="")
        self.zusatz = lade("zusatz.json")
        self.wohnen = lade("wohnen.json")
        self.last = lade("steuerlast.json")
        self.jahr = self.strom["jahr"]
        self.preise = {nr: n[0]["preis"]["H4"] for nr, n in self.strom["gemeinden"].items() if nr in self.gem}
        self.fuss = {nr: w for k in self.steuern.values() for nr, w in k["steuerfuss"].items() if nr in self.gem}
        self.kantone = {}
        for nr, g in self.gem.items():
            self.kantone.setdefault(g["kanton"], []).append(nr)
        if len({g["slug"] for g in self.gem.values()}) != len(self.gem):
            raise SystemExit("Adressen der Gemeinden sind nicht eindeutig")
        namen = [g["name"] for g in self.gem.values()]
        doppelt = {n for n in namen if namen.count(n) > 1}
        for g in self.gem.values():  # gleiche Namen in der Suche mit Kanton zeigen
            g["suche"] = f'{g["name"]} ({g["kanton"]})' if g["name"] in doppelt else g["name"]

    def rahmen(self, titel, beschreibung, pfad, kopf, inhalt, fuss_extra="", indexieren=True, suche_oben=True):
        wurzel = "../" if pfad else ""
        impressum = f'<li><a href="{wurzel}impressum/">Impressum</a></li>' if self.konf["impressum"] else ""
        zaehler = f' data-zaehler="{e(self.konf["zaehler"])}"' if self.konf.get("zaehler") else ""
        robots = "" if indexieren else '<meta name="robots" content="noindex">\n'
        return f"""<!DOCTYPE html>
<html lang="de-CH" data-wurzel="{wurzel}"{zaehler}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titel)}</title>
<meta name="description" content="{e(beschreibung)}">
{robots}<link rel="canonical" href="{self.konf["adresse"]}/{pfad}">
<meta property="og:title" content="{e(titel)}">
<meta property="og:description" content="{e(beschreibung)}">
<link rel="icon" href="{wurzel}favicon.svg" type="image/svg+xml">
<link rel="preload" href="{wurzel}schrift/ibm-plex-sans-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{wurzel}schrift/ibm-plex-sans-condensed-latin-700-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{wurzel}site.css?{fassung("site.css")}">
<script>document.documentElement.classList.add("js")</script>
</head>
<body>
<header class="top"><div class="wrap">
<a class="logo" href="{wurzel or "./"}">gemeinde<b>check</b>.ch</a>
{suchfeld("") if suche_oben else ""}
</div></header>
<div class="wrap head">{kopf}</div>
<main class="wrap">
{inhalt}
{f'<div class="quellen">{fuss_extra}</div>' if fuss_extra else ""}
</main>
<footer><div class="wrap">
<div class="fuss">
<div><a class="logo" href="{wurzel or "./"}">gemeinde<b>check</b>.ch</a><p>Strompreis, Steuerfuss, Wohnkosten, Fördergelder und Handwerker für {zahl(len(self.gem))} Gemeinden in der ganzen Schweiz.</p></div>
<nav aria-label="Kantone"><h2>Kantone</h2><ul class="spalten">{"".join(f'<li><a href="{wurzel}{kanton_slug(k)}/">{KANTONE[k]}</a></li>' for k in KANTONE if k in self.kantone)}</ul></nav>
<nav aria-label="Über die Webseite"><h2>Über die Webseite</h2><ul><li><a href="{wurzel or "./"}">Startseite</a></li>{impressum}<li><a href="{wurzel}datenschutz/">Datenschutz</a></li></ul></nav>
</div>
<p class="recht">Alle Angaben ohne Gewähr. gemeindecheck.ch übernimmt keine Haftung für Richtigkeit, Vollständigkeit und Aktualität der Inhalte. Massgebend sind die Angaben der zuständigen Behörden und Anbieter.</p>
</div></footer>
<script defer src="{wurzel}site.js?{fassung("site.js")}"></script>
</body>
</html>
"""

    def quellen(self, zusatz, kanton=None):
        s, t = self.strom, self.steuern.get(kanton)
        f = self.foerder["kantone"].get(kanton, self.foerder["standard"])
        zeilen = [f'Strompreise: <a href="{e(s["url"])}">{e(s["quelle"])}</a>, abgerufen am {s["stand"]}. Rang selbst berechnet']
        if t:
            zeilen.append(f'Steuerfüsse {t["jahr"]}: <a href="{e(t["url"])}">{e(t["quelle"])}</a>, abgerufen am {t["stand"]}. Rang und Kantonsmittel (Median) selbst berechnet')
        zeilen.append(f'{e(self.verz["quelle"])}, Stand {e(self.verz["stand"])}')
        if kanton:
            zeilen.append(f'Fördergelder: {link_liste(f["quellen"])}, Stand {f["stand"]}')
        if kanton:
            m, p = self.wohnen["mieten"], self.wohnen["praemien"]
            zeilen.append(f'Mieten {m["jahr"]}: <a href="{e(m["url"])}">{e(m["quelle"])}</a>. Krankenkasse {p["jahr"]}: <a href="{e(p["url"])}">{e(p["quelle"])}</a>, abgerufen am {p["stand"]}. Steuern {self.last["jahr"]}: <a href="{e(self.last["url"])}">{e(self.last["quelle"])}</a>')
        if self.orte:
            zeilen.append('Schule, Post, Einkaufen und Betriebe: © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap-Mitwirkende</a> (ODbL), '
                          f'abgerufen am {self.orte_stand}, Luftlinie selbst berechnet')
        if zusatz.get("quellen"):
            zeilen.append(link_liste(zusatz["quellen"]))
        return ("<details><summary>Quellen und Stand der Daten</summary><ul>"
                + "".join(f"<li>{z}</li>" for z in zeilen) + "</ul></details>")

    def gemeinde(self, nr):
        g, name = self.gem[nr], e(self.gem[nr]["name"])
        kanton, k_name, jahr = g["kanton"], KANTONE[g["kanton"]], self.jahr
        k_url = f'../{kanton_slug(kanton)}/'
        preise = {k: self.preise[k] for k in self.kantone[kanton] if k in self.preise}
        fuesse = {k: self.fuss[k] for k in self.kantone[kanton] if k in self.fuss}
        n_total = len(preise)
        plz_text = ", ".join(sorted(g["plz"])) if len(g["plz"]) <= 6 else f'{min(g["plz"])} bis {max(g["plz"])}'
        preis, fuss = self.preise.get(nr), self.fuss.get(nr)
        zusatz = self.zusatz.get(nr, {})
        orte = self.orte.get(nr)
        # Die Anfrage geht an den Partner, darum genügen Name, Adresse und Distanz der Betriebe
        betriebe = {k: [{f: b[f] for f in ("name", "adresse", "km") if f in b} for b in l]
                    for k, l in (orte["betriebe"] if orte else {}).items()}
        p = self.konf["partner"]
        pws, firma = e(p["kurz"]), e(p["name"])
        netze = hat_preis = self.strom["gemeinden"].get(nr, [])
        fakten = []
        if netze:
            r_p, vorjahr = rang(preise, nr), netze[0]["vorjahr"]
            diff = "" if vorjahr is None else (
                f"gleich wie {jahr - 1}" if abs(preis - vorjahr) < .005 else
                f'{abs(preis - vorjahr):.2f} Rp. {"tiefer" if preis < vorjahr else "höher"} als {jahr - 1}')
            fakten.append((f"Strompreis {jahr}", f"{preis:.2f} <small>Rp./kWh</small>", diff))
        if fuss is not None:
            t = self.steuern[kanton]
            einheit, r_s, n_s = t["einheit"], rang(fuesse, nr), len(fuesse)
            fakten.append((f'Steuerfuss Gemeinde {t["jahr"]}', f"{fuss:.2f} <small>{einheit}</small>", f"Rang {r_s} von {n_s} im Kanton"))
        if "einwohner" in zusatz:
            fakten.append(("Einwohner", zahl(zusatz["einwohner"]["zahl"]), e(zusatz["einwohner"]["text"])))
        elif netze and n_total > 1:
            fakten.append(("Strompreis-Rang im Kanton", f"{r_p} von {n_total}", "1 ist der günstigste"))
        fakten = "".join(f'<div class="fact"><div class="k">{a}</div><div class="v num">{b}</div><div class="d">{c}</div></div>' for a, b, c in fakten)
        mehrere = "" if len(netze) < 2 else (
            f'<p class="cap">In {name} gibt es {len(netze)} Netzbetreiber: '
            + und([f'{e(n["name"])} ({n["preis"]["H4"]:.2f} Rp.)' for n in netze])
            + '. Gezeigt ist der günstigste, welcher für dich gilt, hängt von der Adresse ab.</p>')
        if netze:
            rang_text = f'<p class="cap"><strong>Rang {r_p} von {n_total}</strong> im Kanton {k_name}, 1 ist der günstigste Strom.</p>' if n_total > 1 else ""
            strom_block = f"""<h2>Strompreis im Vergleich</h2>
{balken([(g["name"], preis, True), (f"Kanton {k_name}", self.strom["kantone"][kanton]["H4"], False), ("Schweiz", self.strom["schweiz"]["H4"], False)])}
{rang_text}
{mehrere}
<p class="mute cap">Rp./kWh, Tarife {jahr}, Haushalt mit 4’500 kWh</p>"""
        else:
            strom_block = f'<h2>Strompreis</h2><p>Für {name} hat die ElCom keinen Preis {jahr} veröffentlicht.</p>'
        if fuss is not None:
            gleich = [self.gem[k]["name"] for k, w in fuesse.items() if w == fuss and k != nr]
            gleichauf = "" if not gleich else (
                f", gleichauf mit {e(und(gleich))}" if len(gleich) <= 4 else f", gleichauf mit {len(gleich)} weiteren Gemeinden")
            guenstiger = {1: "Keine Gemeinde ist günstiger.", 2: "Nur eine Gemeinde ist günstiger."}.get(r_s, f"{r_s - 1} Gemeinden sind günstiger.")

            def spitze(wort, wert):
                namen = [self.gem[k]["name"] for k, w in fuesse.items() if w == wert]
                return (f"{wort}: {namen[0]}" if len(namen) == 1 else f"{wort} ({len(namen)} Gemeinden)", wert, False)
            steuer_block = f"""<h2>Steuerfuss im Vergleich</h2>
{balken([(g["name"], fuss, True), (f"Kanton {k_name} (Mittel)", statistics.median(fuesse.values()), False), spitze("Tiefster", min(fuesse.values())), spitze("Höchster", max(fuesse.values()))])}
<p class="cap"><strong>Rang {r_s} von {n_s}</strong> im Kanton {k_name}{gleichauf}. {guenstiger}</p>
<p class="mute cap">{"Einheiten" if einheit == "Einheiten" else "Prozent der einfachen Steuer"}, nur Gemeinde, {t["jahr"]}. Steuerfüsse lassen sich nur innerhalb eines Kantons vergleichen.</p>"""
        else:
            steuer_block = f'<h2>Steuerfuss</h2><p>Für den Kanton {k_name} noch nicht erfasst.</p>'
        netzwahl = "" if len(netze) < 2 else (
            '<label for="netz">Netzbetreiber</label><select class="field" id="netz">'
            + "".join(f'<option value="{i}">{e(n["name"])}</option>' for i, n in enumerate(netze)) + "</select>")
        punkte_kwh = lambda p: [p[k] for k in STUFEN]
        if not netze:
            netze = [{"name": "unbekannt", "preis": self.strom["kantone"][kanton]}]
            netzwahl = f'<p class="note">Für {name} gibt es keinen veröffentlichten Preis. Gerechnet wird mit dem Mittel des Kantons.</p>'
        nachbarn = [(self.gem[n]["name"], self.gem[n]["slug"]) if n in self.gem else (re.sub(r" \([A-Z]{2}\)$", "", lade_grenzen()["umrisse"][n][0]), None) for n in g["nachbarn"]]
        nb_links = [f'<a href="../{sl}/">{e(n)}</a>' if sl else e(n) for n, sl in nachbarn]
        karte_svg, ohne_text = karte(nr, self.gem)
        f = self.foerder["kantone"].get(kanton, self.foerder["standard"])
        f_gem = self.foerder["gemeinden"].get(nr) or ["Noch nicht erfasst. Frag direkt bei der Gemeinde nach oder such auf <a href=\"https://www.energiefranken.ch\">energiefranken.ch</a>."]
        punkte = lambda l: "<ul>" + "".join(f"<li>{x}</li>" for x in l) + "</ul>"
        optionen = "".join(f'<option value="{k}">{t}</option>' for k, t in GEWERKE)
        daten = json.dumps({"name": g["name"], "kwh": list(STUFEN.values()), "netze": [punkte_kwh(n["preis"]) for n in netze], "schweiz": punkte_kwh(self.strom["schweiz"]), "betriebe": betriebe, "slug": g["slug"], "kanton": kanton, "partner": {"name": p["name"], "mail": p["mail"]}},
                           ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        kopf = f"""<p class="mute"><a href="{k_url}">Kanton {k_name}</a>{" · " + ("Wahlkreis " if kanton == "LU" else "") + e(g["bezirk"]) if g["bezirk"] else ""} · {plz_text}</p>
<h1>{name}</h1>
<nav class="tabs" aria-label="Bereiche"><a href="#ueberblick">Überblick</a><a href="#strom">Strom</a><a href="#wohnkosten">Wohnkosten</a><a href="#handwerker">Handwerker</a><a href="#foerdergelder">Fördergelder</a></nav>"""
        offerten = mit_offerten(g)
        if offerten:
            handwerker = f"""<h2>Offerten von Handwerkern für {name}</h2>
<p>Du wählst das Vorhaben und, wenn du willst, deine Wunschbetriebe. Unsere Partnerfirma holt die Offerten ein und schickt dir den Vergleich. Dir entstehen dadurch keine Mehrkosten.</p>
<div class="steps" aria-hidden="true"><span data-s="1">1 Vorhaben</span><span data-s="2">2 Betriebe</span><span data-s="3">3 Anfrage</span></div>
<div class="calc">
<noscript>Für das Formular muss JavaScript eingeschaltet sein. Du kannst unsere Partnerfirma auch direkt anfragen: {kontakt(p)}</noscript>
<div class="pane" data-p="1"><label for="gewerk" style="margin-top:0">Was steht an?</label><select class="field" id="gewerk">{optionen}</select>
<div class="btns"><button class="btn" type="button" data-go="2">Betriebe anzeigen</button></div></div>
<div class="pane" data-p="2"><p style="margin:0 0 4px"><strong id="g2"></strong> rund um {name}</p>
<div id="mit"><p style="margin:0">Von welchen Betrieben möchtest du eine Offerte? Die Auswahl ist freiwillig.</p><div id="firms"></div><p class="note">Betriebe aus OpenStreetMap, nach Distanz sortiert. Die Liste ist nicht vollständig, wir haben die Betriebe nicht geprüft.</p></div>
<p class="note" id="ohne">Für dieses Vorhaben sind in der Nähe noch keine Betriebe erfasst.</p>
<label for="eigene">Eigene Handwerker (freiwillig)</label><textarea class="field" id="eigene" rows="2" maxlength="300" placeholder="Name und Ort, ein Betrieb pro Zeile"></textarea>
<p class="mute cap">Nennst du keinen Betrieb, schlagen wir dir über unsere Partnerfirma passende Betriebe vor.</p>
<div class="btns"><button class="btn ghost" type="button" data-go="1">Zurück</button><button class="btn" type="button" data-go="3">Weiter</button></div></div>
<div class="pane" data-p="3"><p style="margin:0" id="sum"></p>
<form id="lead"><div class="two">
<div><label for="vname">Vorname und Name</label><input class="field" id="vname" autocomplete="name" required></div>
<div><label for="tel">Telefon (freiwillig)</label><input class="field" id="tel" type="tel" autocomplete="tel"></div>
<div><label for="strasse">Strasse und Nummer</label><input class="field" id="strasse" autocomplete="street-address" required></div>
<div><label for="ort">PLZ und Ort</label><input class="field" id="ort" required value="{(g["plz"][0] + " ") if len(g["plz"]) == 1 else ""}{name}"></div></div>
<label for="mail">E-Mail</label><input class="field" id="mail" type="email" autocomplete="email" required>
<label for="vorhaben">Dein Vorhaben in zwei, drei Sätzen</label><textarea class="field" id="vorhaben" rows="3" maxlength="600"></textarea>
<p class="note">Unsere Partnerfirma {firma} erhält deine Angaben und gibt sie an die angefragten Betriebe weiter, damit diese offerieren können. <a href="../datenschutz/">Datenschutz</a></p>
<div class="btns"><button class="btn ghost" type="button" data-go="2">Zurück</button><button class="btn" type="submit">Offertanfrage schicken</button></div></form>
<div id="fertig" tabindex="-1" hidden><h3>Noch auf «Senden» drücken</h3><p>Dein E-Mail-Programm öffnet sich mit der fertigen Anfrage. Sobald du dort auf «Senden» drückst, ist sie unterwegs.</p>
<div class="btns"><a class="btn" id="senden" href="mailto:{e(p["mail"])}">E-Mail öffnen</a><button class="btn ghost" type="button" id="kopieren">Text kopieren</button></div>
<p class="mute">Öffnet sich nichts? Kopiere den Text und schicke ihn an {e(p["mail"])}.</p>
<details><summary>Text der Anfrage</summary><pre id="text"></pre></details>
<div class="lvl"><h3>Dein Ansprechpartner: {firma}</h3>
<p>{pws} ist die Partnerfirma von gemeindecheck.ch und bearbeitet deine Anfrage weiter. Dir entstehen dadurch keine Mehrkosten.</p>
<ol class="ablauf"><li>{pws} fragt deine Wunschbetriebe an. Hast du keine genannt, schlägt {pws} passende Betriebe vor.</li><li>{pws} stellt die Offerten einander gegenüber.</li><li>Der Vergleich wird dir bald per E-Mail zugestellt.</li></ol>
<p>Hast du weitere Fragen, melde dich direkt bei {pws}:<br>{kontakt(p)}</p></div></div></div>
</div>"""
        else:
            def liste(k):
                return "".join(f'<div class="shop"><strong>{e(b["name"])}</strong><span class="km num">{b["km"]:.1f} km</span><span class="ad">{e(b.get("adresse", ""))}</span></div>'
                               for b in betriebe.get(k, [])) or "<p>In der Nähe sind keine Betriebe erfasst.</p>"
            handwerker = (f'<h2>Handwerker rund um {name}</h2><p>Offerten über unsere Partnerfirma gibt es hier noch nicht. Diese Betriebe kannst du direkt anfragen.</p>'
                          + "".join(f'<details class="gewerk"><summary>{t}</summary><div class="shops">{liste(k)}</div></details>' for k, t in GEWERKE)
                          + '<p class="note">Betriebe aus OpenStreetMap, nach Distanz sortiert. Die Liste ist nicht vollständig, wir haben die Betriebe nicht geprüft.</p>')
            betriebe = {}
            daten = json.dumps(json.loads(daten) | {"betriebe": {}}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        inhalt = f"""<section class="view" data-tab="ueberblick">
<div class="facts">{fakten}</div>
{strom_block}
{steuer_block}
<h2>{name} und {"seine Nachbarn" if len(nachbarn) != 1 else "sein Nachbar"}</h2>
<div class="map">{karte_svg}</div>
<p class="mute cap">Gemeindegrenzen vereinfacht. {"Grenzt an " + und(nb_links) + "." if nb_links else ""}{" Aus Platzgründen ohne Namen: " + e(", ".join(ohne_text)) + "." if ohne_text else ""}</p>
{orte_block(g, orte, zusatz)}
{anlaesse_block(zusatz)}
</section>
<section class="view" data-tab="strom">
<h2>Was kostet der Strom in {name}?</h2>
<div class="calc">
<div class="presets" role="group" aria-label="Typischer Verbrauch"><button type="button" data-kwh="2500">Wohnung</button><button type="button" data-kwh="4500">Einfamilienhaus</button><button type="button" data-kwh="13000">Haus mit Wärmepumpe</button></div>
{netzwahl}
<label for="kwh">Verbrauch pro Jahr in kWh</label>
<input class="field num" id="kwh" type="number" inputmode="numeric" min="0" step="100" value="2500">
<div class="out" aria-live="polite"><div><div class="mute">Kosten {jahr} pro Jahr</div><div class="v num" id="cost"></div></div><div><div class="mute">Pro Monat</div><div class="v num" id="month"></div></div><div><div class="mute">Gegenüber Schweizer Mittel</div><div class="v num" id="diff"></div></div></div>
<details><summary>So wird gerechnet</summary>
<p>Grundlage sind die Preise {jahr} der ElCom für vier typische Haushalte mit 1’600, 2’500, 4’500 und 13’000 kWh pro Jahr (Standardprodukt, inklusive Netz, Abgaben und Mehrwertsteuer). Für einen Verbrauch dazwischen rechnen wir anteilig. Netzbetreiber: {und([e(n["name"]) for n in netze])}.</p>
<p>Leistungstarife sind nicht eingerechnet. Einzelne Netzbetreiber verrechnen zusätzlich die höchste bezogene Leistung. Die Zahl hier ist eine grobe Übersicht, verbindlich ist das Tarifblatt des Versorgers.</p></details>
</div>
</section>
<section class="view" data-tab="wohnkosten">
<h2>Was kostet das Wohnen in {name}?</h2>
<p>Vergleiche deinen heutigen Wohnort mit {name}. Alle Felder kannst du mit deinen eigenen Zahlen überschreiben.</p>
<div class="calc" id="wohnen">
<noscript>Für den Vergleich muss JavaScript eingeschaltet sein.</noscript>
<label for="w-ort" style="margin-top:0">Wo wohnst du heute?</label><input class="field" id="w-ort" list="w-liste" placeholder="Gemeinde oder PLZ" autocomplete="off"><datalist id="w-liste"></datalist>
<p class="mute cap" id="w-meldung" role="status">Ohne Angabe siehst du nur die Kosten in {name}.</p>
<div class="drei">
<div><label for="w-erw">Erwachsene ab 26</label><input class="field num" id="w-erw" type="number" inputmode="numeric" min="0" max="9" value="2"></div>
<div><label for="w-jung">Junge von 19 bis 25</label><input class="field num" id="w-jung" type="number" inputmode="numeric" min="0" max="9" value="0"></div>
<div><label for="w-kind">Kinder bis 18</label><input class="field num" id="w-kind" type="number" inputmode="numeric" min="0" max="9" value="0"></div>
<div><label for="w-stand">Besteuert als</label><select class="field" id="w-stand"><option value="einzeln">Alleinstehend</option><option value="heirat" selected>Verheiratet</option><option value="paar">Paar ohne Heirat</option></select></div>
<div><label for="w-lohn">Bruttolohn pro Jahr, ganzer Haushalt</label><input class="field num" id="w-lohn" type="text" inputmode="numeric" autocomplete="off" value="84’300"></div>
<div><label for="w-kwh">Strom in kWh pro Jahr</label><input class="field num" id="w-kwh" type="text" inputmode="numeric" autocomplete="off" value="2’500"></div>
</div>
<div class="zwei">
<fieldset id="w-a"><legend>Heute</legend></fieldset>
<fieldset id="w-b"><legend>{name}</legend></fieldset>
</div>
<div aria-live="polite" id="w-ergebnis"></div>
<details><summary>So wird gerechnet</summary>
<p>Miete: Durchschnitt des Kantons pro m² nach Zimmerzahl ({self.wohnen["mieten"]["jahr"]}) mal Wohnfläche, ohne Nebenkosten. Bestehende Mieten sind dabei, freie Wohnungen kosten meist mehr. Für einzelne Gemeinden veröffentlicht der Bund keine Mieten und keine Kaufpreise.</p>
<p>Eigentum: Zins auf der Hypothek plus 1 % des Kaufpreises pro Jahr für Unterhalt und Nebenkosten. Die Amortisation ist nicht eingerechnet.</p>
<p>Krankenkasse: mittlere Prämie {self.wohnen["praemien"]["jahr"]} der Prämienregion über alle Kassen und Franchisen, nur Grundversicherung. Deine Kasse kann günstiger oder teurer sein.</p>
<p>Strom: Preise {jahr} der ElCom für den günstigsten Netzbetreiber der Gemeinde. Lohn: Als Vorgabe steht der mittlere Lohn einer Vollzeitstelle in der Schweiz, 7’024 Franken pro Monat (Bundesamt für Statistik, 2024).</p>
<p>Steuern: Schätzung für Kanton, Gemeinde, Kirche und Bund nach dem Lohn, mit den üblichen Abzügen, ohne Vermögen. Grundlage ist die letzte amtliche Tabelle für alle Gemeinden, sie ist von {self.last["jahr"]}. Seither haben Kantone und Gemeinden ihre Steuern geändert, der heutige Betrag kann deutlich abweichen. Genauer wird es, wenn du deine Steuerrechnung einträgst.</p>
<p>«Verheiratet» gilt auch für eingetragene Partnerschaften, gerechnet wird mit einem Lohn. Beim Paar ohne Heirat rechnen wir mit zwei gleichen Löhnen. Kinder senken die Steuern nur bei «Verheiratet».</p>
<p>Vom Bruttolohn gehen zusätzlich die Abzüge für AHV und Pensionskasse weg.</p></details>
</div>
</section>
<section class="view" data-tab="handwerker">
{handwerker}
<p class="mute cap">Für viele Vorhaben gibt es Beiträge. <a href="#foerdergelder">Fördergelder ansehen</a></p>
</section>
<section class="view" data-tab="foerdergelder">
<h2>Fördergelder für Hauseigentümer in {name}</h2>
<div class="lvl"><h3>Kanton {k_name}</h3>{punkte(f["kanton"])}</div>
<div class="lvl"><h3>Bund</h3>{punkte(self.foerder["bund"])}</div>
<div class="lvl"><h3>Gemeinde {name}</h3>{punkte(f_gem)}</div>
<p class="note">{f["hinweis"]}</p>
<div class="btns"><a class="btn" href="#handwerker">{"Offerten anfragen" if offerten else "Handwerker in der Nähe"}</a></div>
</section>
<script type="application/json" id="seitendaten">{daten}</script>"""
        return self.rahmen(
            f"{g['suche']}: Strompreis, {'Steuerfuss, ' if fuss is not None else ''}Fördergelder | gemeindecheck.ch",
            f"{g['suche']} auf einen Blick: " + (f"Strompreis {jahr} {preis:.2f} Rp./kWh, " if hat_preis else "") + (f"Steuerfuss {fuss:.2f} {einheit}, " if fuss is not None else "")
            + "Nachbargemeinden, Schule, Post, Einkaufen, Handwerker und Fördergelder.",
            f"{g['slug']}/", kopf, inhalt, self.quellen(zusatz, kanton))

    def startseite(self):
        def eintrag(k):
            if k not in self.kantone:
                return f"<li>{KANTONE[k]}</li>"
            n = len(self.kantone[k])
            return f'<li><a href="{kanton_slug(k)}/">{KANTONE[k]}<small>{n} Gemeinde{"n" if n != 1 else ""}</small></a></li>'
        kopf = ('<div class="start"><h1>Was kostet deine Gemeinde?</h1>'
                '<p class="intro">Strompreis, Steuerfuss, Fördergelder und Handwerker auf einen Blick.</p>'
                + suchfeld(" gross") + "</div>")
        inhalt = ('<h2>Oder wähle deinen Kanton</h2><ul class="kantone">' + "".join(map(eintrag, KANTONE)) + "</ul>")
        return self.rahmen("gemeindecheck.ch: Strompreis, Steuerfuss und Fördergelder deiner Gemeinde",
                           f"Gemeinde oder PLZ suchen und Strompreis, Fördergelder und Handwerker sehen. {zahl(len(self.gem))} Gemeinden in der ganzen Schweiz.",
                           "", kopf, inhalt, self.quellen({}), suche_oben=False)

    def kantonsseite(self, k):
        name, nummern, bezirke = KANTONE[k], self.kantone[k], {}
        for nr in nummern:
            bezirke.setdefault(self.gem[nr]["bezirk"], []).append(self.gem[nr])
        listen = "".join(
            (f'<h3 class="kreis">{e(b)}</h3>' if len(bezirke) > 1 and b else "") + '<ul class="liste">'
            + "".join(f'<li><a href="../{g["slug"]}/">{e(g["name"])}</a></li>' for g in sorted(gs, key=lambda g: g["slug"])) + "</ul>"
            for b, gs in sorted(bezirke.items()))
        kopf = f'<p class="mute"><a href="../">Alle Kantone</a></p><h1>Kanton {name}</h1>'
        inhalt = (f'<p class="intro">Tippe auf deine Gemeinde. Kleine Gemeinden siehst du besser, wenn du näher zoomst.</p><div class="map kanton">{kantonskarte(k, self.gem)}</div>'
                  '<p class="mute cap">Gemeindegrenzen vereinfacht. Alle Gemeinden stehen auch in der Liste.</p>'
                  f'<h2>Alle {len(nummern)} Gemeinden</h2>' + listen)
        return self.rahmen(f"Kanton {name}: alle Gemeinden im Vergleich | gemeindecheck.ch",
                           f"Strompreis, Fördergelder und Handwerker für {len(nummern)} Gemeinden im Kanton {name}.",
                           f"{kanton_slug(k)}/", kopf, inhalt, self.quellen({}, k))

    def datenschutz(self):
        p = self.konf["partner"]
        pws = e(p["kurz"])
        messung, statistik = ", misst keine Besuche und bindet keine fremden Dienste ein", ""
        if self.konf.get("zaehler"):
            messung = " und erkennt keine einzelnen Personen"
            statistik = """<h2>Statistik</h2>
<p>Wir zählen, welche Seiten und Reiter aufgerufen werden und wie oft jemand eine Offertanfrage startet, dazu das Vorhaben und den Kanton. Die Zahlen nutzen wir, um die Webseite zu verbessern, und zeigen sie zusammengefasst auch Partnerfirmen.</p>
<p>Dafür nutzen wir den Dienst <a href="https://www.goatcounter.com/help/privacy">GoatCounter</a>. Er arbeitet ohne Cookies und erhält beim Aufruf technische Daten wie die Seite, die Herkunft, den Browser und die Bildschirmgrösse. Die IP-Adresse wird nicht gespeichert. Namen, E-Mail-Adressen und deine Eingaben, zum Beispiel Lohn oder Miete, schicken wir nie mit.</p>
"""
        return self.rahmen("Datenschutz | gemeindecheck.ch", "Wie gemeindecheck.ch mit Daten umgeht.", "datenschutz/", "<h1>Datenschutz</h1>",
                           f"""<p>gemeindecheck.ch setzt keine Cookies{messung}. Verantwortlich für die Webseite ist der Betreiber gemäss <a href="../impressum/">Impressum</a>.</p>
<h2>Offerten anfragen</h2>
<p>Was du ins Formular eingibst, bleibt in deinem Browser, bis du die E-Mail selbst abschickst. gemeindecheck.ch speichert nichts davon.</p>
<p>Die E-Mail geht an unsere Partnerfirma {e(p["name"])}. {pws} erhält deinen Namen, deine Kontaktdaten, die Adresse des Objekts, dein Vorhaben und deine Wunschbetriebe. {pws} braucht diese Angaben, um Offerten einzuholen und dir den Vergleich zu schicken, und gibt sie dafür an die angefragten Betriebe weiter.</p>
<p>Für diese Angaben ist {pws} verantwortlich. Bei {pws} kannst du Auskunft, Berichtigung oder Löschung verlangen:</p>
<p>{kontakt(p)}</p>
<h2>Wohnkosten</h2>
<p>Was du im Wohnkosten-Vergleich eingibst, wird nur in deinem Browser gerechnet und nirgends gespeichert oder verschickt.</p>
{statistik}<h2>Aufruf der Webseite</h2>
<p>Die Seite liegt bei GitHub Pages. GitHub, Inc. (USA) speichert beim Aufruf technische Daten wie die IP-Adresse. Mehr dazu in der <a href="https://docs.github.com/de/site-policy/privacy-policies/github-general-privacy-statement">Datenschutzerklärung von GitHub</a>.</p>
<p>Links zu anderen Seiten, zum Beispiel OpenStreetMap, führen zu Anbietern mit eigenen Regeln.</p>""", indexieren=False)

    def schreibe(self):
        shutil.rmtree(DIST, ignore_errors=True)
        shutil.copytree(HIER / "seite", DIST)

        def ab(pfad, text):
            ziel = DIST / pfad
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text(text, encoding="utf-8")
        ab("index.html", self.startseite())
        for k in self.kantone:
            ab(f"{kanton_slug(k)}/index.html", self.kantonsseite(k))
        ab("datenschutz/index.html", self.datenschutz())
        if self.konf["impressum"]:
            ab("impressum/index.html", self.rahmen(
                "Impressum | gemeindecheck.ch", "Impressum von gemeindecheck.ch.", "impressum/", "<h1>Impressum</h1>",
                "<p>" + "<br>".join(e(z) for z in self.konf["impressum"]) + "</p>", indexieren=False))
        for nr, g in self.gem.items():
            ab(f"{g['slug']}/index.html", self.gemeinde(nr))
        liste = sorted(([g["suche"], g["slug"], g["plz"]] for g in self.gem.values()), key=lambda x: x[1])
        ab("gemeinden.js", "window.GEMEINDEN=" + json.dumps(liste, ensure_ascii=False, separators=(",", ":")) + ";\n")
        # Zahlen aller Gemeinden für den Wohnkosten-Vergleich, werden erst beim Öffnen des Reiters geladen
        pr = self.wohnen["praemien"]["gemeinden"]
        zeilen = {}
        for nr, g in self.gem.items():
            netze = self.strom["gemeinden"].get(nr)
            preis = netze[0]["preis"] if netze else self.strom["kantone"][g["kanton"]]
            zeilen[g["slug"]] = [g["kanton"], [preis[k] for k in STUFEN], pr[nr]]
        ab("wohnen.js", "window.WOHNEN=" + json.dumps({"mieten": self.wohnen["mieten"]["kantone"], "orte": zeilen}, ensure_ascii=False, separators=(",", ":")) + ";\n")
        # Steuern je Gemeinde einzeln, damit ein Vergleich nur zwei kleine Dateien lädt
        l = self.last
        ab("steuern/bund.json", json.dumps({"lohn": l["lohn"], "bund": l["bund"]}, separators=(",", ":")))
        for nr, g in self.gem.items():
            ab(f'steuern/{g["slug"]}.json', json.dumps({"w": l["gemeinden"][nr], "mittel": nr in l["geschaetzt"]}, separators=(",", ":")))
        adr = self.konf["adresse"]
        ab("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           + "".join(f"<url><loc>{adr}/{p}</loc></url>" for p in ["", *(kanton_slug(k) + "/" for k in self.kantone)] + [g["slug"] + "/" for g in self.gem.values()]) + "</urlset>\n")
        ab("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {adr}/sitemap.xml\n")
        ab("404.html", f'<!DOCTYPE html><html lang="de-CH"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Seite nicht gefunden</title>'
           f'<body style="font:18px/1.5 Arial,sans-serif;margin:15vh auto;max-width:30em;padding:0 16px"><h1>Seite nicht gefunden</h1><p><a href="{adr}/">Zu allen Gemeinden</a></p></body></html>\n')


def pruefe():
    """Bricht den Bau ab, wenn ein interner Link ins Leere führt oder ein Platzhalter stehen blieb."""
    fehler = []
    for datei in DIST.rglob("index.html"):
        text = datei.read_text(encoding="utf-8")
        ids = re.findall(r'\sid="([^"]+)"', text)
        fehler += [f"{datei}: doppelte id {i}" for i in {i for i in ids if ids.count(i) > 1}]
        for ziel in re.findall(r'(?:href|src)="([^"#:]+)"', text):
            p = (datei.parent / ziel.split("?")[0]).resolve()
            if not (p / "index.html" if p.is_dir() else p).exists():
                fehler.append(f"{datei}: Link {ziel} fehlt")
        if re.search(r">(None|nan)<", text):
            fehler.append(f"{datei}: leerer Wert")
    if fehler:
        raise SystemExit("\n".join(fehler))


if __name__ == "__main__":
    s = Seite()
    s.schreibe()
    pruefe()
    print(f"{len(s.gem)} Gemeinden gebaut nach {DIST}")
    if not s.konf["impressum"]:
        print("Hinweis: Impressum fehlt noch (daten/seite.json)")
