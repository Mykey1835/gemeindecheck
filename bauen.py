#!/usr/bin/env python3
"""Baut aus daten/ und seite/ die fertige Webseite in dist/. Braucht nur Python."""
import datetime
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


KANTONE = ["Aargau", "Appenzell Ausserrhoden", "Appenzell Innerrhoden", "Basel-Landschaft", "Basel-Stadt", "Bern", "Freiburg",
           "Genf", "Glarus", "Graubünden", "Jura", "Luzern", "Neuenburg", "Nidwalden", "Obwalden", "Schaffhausen", "Schwyz",
           "Solothurn", "St. Gallen", "Tessin", "Thurgau", "Uri", "Waadt", "Wallis", "Zug", "Zürich"]
# Erfasste Kantone und ihre Seite. «luzern» allein ist die Stadt.
KANTON_SEITEN = {"Luzern": "kanton-luzern"}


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


def karte(g, slugs):
    k = g["karte"]
    formen, texte = [], []
    for n in k["nachbarn"]:
        form = f'<path d="{e(n["d"])}"><title>{e(n["name"])}</title></path>'
        if n["name"] in slugs:
            form = f'<a href="../{slugs[n["name"]]}/" aria-label="{e(n["name"])}">{form}</a>'
        formen.append(form)
    for name, t, klasse in [(g["name"], k["text"], ' class="me"')] + [(n["name"], n["text"], "") for n in k["nachbarn"]]:
        if t:
            texte.append(f'<text x="{t[0]}" y="{t[1]}" font-size="{t[2]:g}"{klasse}>{e(name)}</text>')
    return (f'<svg viewBox="0 0 400 400" role="group" aria-label="Karte: {e(g["name"])} mit den angrenzenden Gemeinden">'
            + "".join(formen) + f'<path d="{e(k["d"])}" class="me"/>' + "".join(texte) + "</svg>")


def ringe(d):
    return [[tuple(map(float, p.split(","))) for p in re.split("[LM]", r) if p] for r in d.split("Z") if r]


def lage(g_ringe):
    """Mittelpunkt und Ausdehnung einer Form, für den Vergleich derselben Form auf zwei Karten."""
    pkt = sorted({p for r in g_ringe for p in r})
    mx, my = (sum(p[i] for p in pkt) / len(pkt) for i in (0, 1))
    return mx, my, (sum((x - mx) ** 2 + (y - my) ** 2 for x, y in pkt) / len(pkt)) ** .5, len(pkt)


def kantonsformen(gem):
    """Setzt die Gemeindekarten zu einer Karte zusammen. Jede Karte hat einen eigenen Massstab,
    gemeinsame Formen verbinden sie. Ergebnis: Nummer -> Ringe, Breite 800."""
    karten = {nr: {f["name"]: lage(ringe(f["d"])) for f in [{"name": g["name"], "d": g["karte"]["d"]}, *g["karte"]["nachbarn"]]}
              for nr, g in gem.items()}
    umrechnung, bekannt = {}, {}  # bekannt: Lage jeder Form auf der gemeinsamen Karte, auch ausserkantonaler
    while len(umrechnung) < len(gem):
        for nr, karte_nr in karten.items():
            if nr in umrechnung:
                continue
            gleich = [n for n, l in karte_nr.items() if n in bekannt and bekannt[n][3] == l[3]]
            if gleich or not umrechnung:
                # Über die grösste gemeinsame Form umrechnen, das ist am genausten
                n = max(gleich or karte_nr, key=lambda n: karte_nr[n][2])
                ax, ay, ag, _ = bekannt.get(n, karte_nr[n])
                bx, by, bg, _ = karte_nr[n]
                k = ag / bg
                dx, dy = ax - k * bx, ay - k * by
                umrechnung[nr] = (k, dx, dy)
                for name, (x, y, g, anzahl) in karte_nr.items():
                    bekannt.setdefault(name, (k * x + dx, k * y + dy, k * g, anzahl))
                break
        else:
            raise SystemExit("Kantonskarte: nicht alle Gemeinden hängen zusammen")
    formen = {nr: [[(k * x + dx, k * y + dy) for x, y in r] for r in ringe(gem[nr]["karte"]["d"])]
              for nr, (k, dx, dy) in umrechnung.items()}
    alle = [p for rs in formen.values() for r in rs for p in r]
    x0, y0 = min(p[0] for p in alle), min(p[1] for p in alle)
    m = 796 / (max(p[0] for p in alle) - x0)
    formen = {nr: [[(m * (x - x0) + 2, m * (y - y0) + 2) for x, y in r] for r in rs] for nr, rs in formen.items()}
    return formen, max(p[1] for rs in formen.values() for r in rs for p in r) + 2


def platz(rs, name, groessen):
    """Grösste Schrift, mit der der Name in die Form passt: (x, y, Schriftgrösse) oder None."""
    def strecken(y):
        xs = sorted(x1 + (y - y1) * (x2 - x1) / (y2 - y1) for r in rs
                    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]) if (y1 > y) != (y2 > y))
        return list(zip(xs[::2], xs[1::2]))
    oben, unten = min(y for r in rs for _, y in r), max(y for r in rs for _, y in r)
    for gr in groessen:
        beste, y = None, oben + gr * .5
        while y < unten - gr * .5:
            for l, r in strecken(y):
                for h in (-.4, .4):
                    l, r = max(((max(l, a), min(r, b)) for a, b in strecken(y + h * gr)), key=lambda t: t[1] - t[0], default=(0, 0))
                if not beste or r - l > beste[0]:
                    beste = (r - l, (l + r) / 2, y)
            y += 1.5
        if beste and beste[0] >= len(name) * gr * .56:
            return beste[1], beste[2], gr
    return None


def kantonskarte(gem):
    formen, hoehe = kantonsformen(gem)
    flaechen, texte = [], []
    for nr, rs in formen.items():
        name = gem[nr]["name"]
        d = "".join("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in r) + "Z" for r in rs)
        flaechen.append(f'<a href="../{gem[nr]["slug"]}/" aria-label="{e(name)}"><path d="{d}"><title>{e(name)}</title></path></a>')
        # Beschriftung einmal für grosse Bildschirme, einmal für das Handy (dort ist die Karte etwa 2.4-mal kleiner)
        for klasse, groessen in (("breit", (15, 13, 11.5, 10)), ("schmal", (26, 23))):
            if t := platz(rs, name, groessen):
                texte.append(f'<text class="{klasse}" x="{t[0]:.0f}" y="{t[1]:.0f}" font-size="{t[2]}">{e(name)}</text>')
    return (f'<svg viewBox="0 0 800 {hoehe:.0f}" role="group" aria-label="Karte der Gemeinden im Kanton Luzern">'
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
        self.orte = lade("orte.json", {"gemeinden": {}})
        self.zusatz = lade("zusatz.json")
        self.jahr = self.strom["jahr"]
        self.preise = {nr: self.strom["gemeinden"][nr][0]["preis"]["H4"] for nr in self.gem}
        self.fuss = {nr: self.steuern["steuerfuss"][nr] for nr in self.gem}
        self.slugs = {g["name"]: g["slug"] for g in self.gem.values()}
        if len(self.slugs) != len(self.gem) or len(set(self.slugs.values())) != len(self.gem):
            raise SystemExit("Gemeindenamen oder Adressen sind nicht eindeutig")

    def rahmen(self, titel, beschreibung, pfad, kopf, inhalt, fuss_extra="", indexieren=True, suche_oben=True):
        wurzel = "../" if pfad else ""
        impressum = f' · <a href="{wurzel}impressum/">Impressum</a>' if self.konf["impressum"] else ""
        robots = "" if indexieren else '<meta name="robots" content="noindex">\n'
        return f"""<!DOCTYPE html>
<html lang="de-CH" data-wurzel="{wurzel}">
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
<link rel="stylesheet" href="{wurzel}site.css">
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
<footer>
<p>Alle Angaben ohne Gewähr. gemeindecheck.ch übernimmt keine Haftung für Richtigkeit, Vollständigkeit und Aktualität der Inhalte. Massgebend sind die Angaben der zuständigen Behörden und Anbieter.</p>
{fuss_extra}
<p><a href="{wurzel or "./"}">Startseite</a> · <a href="{wurzel}datenschutz/">Datenschutz</a>{impressum}</p>
</footer>
</main>
<script defer src="{wurzel}gemeinden.js"></script>
<script defer src="{wurzel}site.js"></script>
</body>
</html>
"""

    def quellen(self, zusatz):
        s, t = self.strom, self.steuern
        zeilen = [
            f'Strompreise: <a href="{e(s["url"])}">{e(s["quelle"])}</a>, abgerufen am {s["stand"]}. Rang selbst berechnet',
            f'Steuerfüsse {t["jahr"]}: <a href="{e(t["url"])}">{e(t["quelle"])}</a>, abgerufen am {t["stand"]}. Rang und Kantonsmittel (Median) selbst berechnet',
            f'{e(self.verz["quelle"])}, Stand {e(self.verz["stand"])}',
            f'Fördergelder: {link_liste(self.foerder["quellen"])}, Stand {self.foerder["stand"]}',
        ]
        if self.orte["gemeinden"]:
            zeilen.append('Schule, Post, Einkaufen und Betriebe: © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap-Mitwirkende</a> (ODbL), '
                          f'abgerufen am {self.orte["stand"]}, Luftlinie selbst berechnet')
        if zusatz.get("quellen"):
            zeilen.append(link_liste(zusatz["quellen"]))
        return ("<details><summary>Quellen und Stand der Daten</summary><ul>"
                + "".join(f"<li>{z}</li>" for z in zeilen) + "</ul></details>")

    def gemeinde(self, nr):
        g, name = self.gem[nr], e(self.gem[nr]["name"])
        n_total, jahr = len(self.gem), self.jahr
        preis, fuss = self.preise[nr], self.fuss[nr]
        r_p, r_s = rang(self.preise, nr), rang(self.fuss, nr)
        zusatz = self.zusatz.get(nr, {})
        orte = self.orte["gemeinden"].get(nr)
        # Die Anfrage geht an den Partner, darum genügen Name, Adresse und Distanz der Betriebe
        betriebe = {k: [{f: b[f] for f in ("name", "adresse", "km") if f in b} for b in l]
                    for k, l in (orte["betriebe"] if orte else {}).items()}
        p = self.konf["partner"]
        pws, firma = e(p["kurz"]), e(p["name"])
        netze = self.strom["gemeinden"][nr]
        vorjahr = netze[0]["vorjahr"]
        diff = "" if vorjahr is None else (
            f"gleich wie {jahr - 1}" if abs(preis - vorjahr) < .005 else
            f'{abs(preis - vorjahr):.2f} Rp. {"tiefer" if preis < vorjahr else "höher"} als {jahr - 1}')
        if "einwohner" in zusatz:
            dritte = ("Einwohner", zahl(zusatz["einwohner"]["zahl"]), e(zusatz["einwohner"]["text"]))
        else:
            dritte = ("Strompreis-Rang im Kanton", f"{r_p} von {n_total}", "1 ist der günstigste")
        gleich = [self.gem[k]["name"] for k, w in self.fuss.items() if w == fuss and k != nr]
        gleichauf = "" if not gleich else (
            f", gleichauf mit {e(und(gleich))}" if len(gleich) <= 4 else f", gleichauf mit {len(gleich)} weiteren Gemeinden")
        guenstiger = {1: "Keine Gemeinde ist günstiger.", 2: "Nur eine Gemeinde ist günstiger."}.get(r_s, f"{r_s - 1} Gemeinden sind günstiger.")

        def spitze(wort, wert):
            namen = [self.gem[k]["name"] for k, w in self.fuss.items() if w == wert]
            return (f"{wort}: {namen[0]}" if len(namen) == 1 else f"{wort} ({len(namen)} Gemeinden)", wert, False)
        mehrere = "" if len(netze) == 1 else (
            f'<p class="cap">In {name} gibt es {len(netze)} Netzbetreiber: '
            + und([f'{e(n["name"])} ({n["preis"]["H4"]:.2f} Rp.)' for n in netze])
            + '. Gezeigt ist der günstigste, welcher für dich gilt, hängt von der Adresse ab.</p>')
        netzwahl = "" if len(netze) == 1 else (
            '<label for="netz">Netzbetreiber</label><select class="field" id="netz">'
            + "".join(f'<option value="{i}">{e(n["name"])}</option>' for i, n in enumerate(netze)) + "</select>")
        punkte_kwh = lambda p: [p[k] for k in STUFEN]
        nachbarn = [n["name"] for n in g["karte"]["nachbarn"]]
        nb_links = [f'<a href="../{self.slugs[n]}/">{e(n)}</a>' if n in self.slugs else e(n) for n in nachbarn]
        ohne_text = [n["name"] for n in g["karte"]["nachbarn"] if not n["text"]]
        f = self.foerder
        f_gem = f["gemeinden"].get(nr) or ["Noch nicht erfasst. Frag direkt bei der Gemeinde nach."]
        punkte = lambda l: "<ul>" + "".join(f"<li>{x}</li>" for x in l) + "</ul>"
        optionen = "".join(f'<option value="{k}">{t}</option>' for k, t in GEWERKE)
        daten = json.dumps({"name": g["name"], "kwh": list(STUFEN.values()), "netze": [punkte_kwh(n["preis"]) for n in netze], "schweiz": punkte_kwh(self.strom["schweiz"]), "betriebe": betriebe, "partner": {"name": p["name"], "mail": p["mail"]}},
                           ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        kopf = f"""<p class="mute"><a href="../kanton-luzern/">Kanton Luzern</a> · Wahlkreis {e(g["wahlkreis"])} · {", ".join(g["plz"])}</p>
<h1>{name}</h1>
<nav class="tabs" aria-label="Bereiche"><a href="#ueberblick">Überblick</a><a href="#strom">Strom</a><a href="#handwerker">Handwerker</a><a href="#foerdergelder">Fördergelder</a></nav>"""
        inhalt = f"""<section class="view" data-tab="ueberblick">
<div class="facts">
<div class="fact"><div class="k">Strompreis {jahr}</div><div class="v num">{preis:.2f} <small>Rp./kWh</small></div><div class="d">{diff}</div></div>
<div class="fact"><div class="k">Steuerfuss Gemeinde {self.steuern["jahr"]}</div><div class="v num">{fuss:.2f} <small>Einheiten</small></div><div class="d">Rang {r_s} von {n_total} im Kanton</div></div>
<div class="fact"><div class="k">{dritte[0]}</div><div class="v num">{dritte[1]}</div><div class="d">{dritte[2]}</div></div>
</div>
<h2>Strompreis im Vergleich</h2>
{balken([(g["name"], preis, True), ("Kanton Luzern", self.strom["kanton"]["H4"], False), ("Schweiz", self.strom["schweiz"]["H4"], False)])}
<p class="cap"><strong>Rang {r_p} von {n_total}</strong> im Kanton Luzern, 1 ist der günstigste Strom.</p>
{mehrere}
<p class="mute cap">Rp./kWh, Tarife {jahr}, Haushalt mit 4’500 kWh</p>
<h2>Steuerfuss im Vergleich</h2>
{balken([(g["name"], fuss, True), ("Kanton Luzern (Mittel)", statistics.median(self.fuss.values()), False), spitze("Tiefster", min(self.fuss.values())), spitze("Höchster", max(self.fuss.values()))])}
<p class="cap"><strong>Rang {r_s} von {n_total}</strong> im Kanton Luzern{gleichauf}. {guenstiger}</p>
<p class="mute cap">Einheiten der Gemeinde, {self.steuern["jahr"]}</p>
<h2>{name} und {"seine Nachbarn" if len(nachbarn) > 1 else "sein Nachbar"}</h2>
<div class="map">{karte(g, self.slugs)}</div>
<p class="mute cap">Gemeindegrenzen vereinfacht. Grenzt an {und(nb_links)}.{" Auf der Karte aus Platzgründen nicht beschriftet: " + e(", ".join(ohne_text)) + "." if ohne_text else ""}</p>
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
<section class="view" data-tab="handwerker">
<h2>Offerten von Handwerkern für {name}</h2>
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
<div><label for="ort">PLZ und Ort</label><input class="field" id="ort" required value="{e(g["plz"][0])} {name}"></div></div>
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
</div>
<p class="mute cap">Für viele Vorhaben gibt es Beiträge. <a href="#foerdergelder">Fördergelder ansehen</a></p>
</section>
<section class="view" data-tab="foerdergelder">
<h2>Fördergelder für Hauseigentümer in {name}</h2>
<div class="lvl"><h3>Kanton Luzern</h3>{punkte(f["kanton"])}</div>
<div class="lvl"><h3>Bund</h3>{punkte(f["bund"])}</div>
<div class="lvl"><h3>Gemeinde {name}</h3>{punkte(f_gem)}</div>
<p class="note">{f["hinweis"]}</p>
<div class="btns"><a class="btn" href="#handwerker">Offerten anfragen</a></div>
</section>
<script type="application/json" id="seitendaten">{daten}</script>"""
        return self.rahmen(
            f"{g['name']}: Strompreis, Steuerfuss, Fördergelder | gemeindecheck.ch",
            f"{g['name']} auf einen Blick: Strompreis {jahr} {preis:.2f} Rp./kWh, Steuerfuss {fuss:.2f} Einheiten, Nachbargemeinden, Schule, Post, Einkaufen, Handwerker und Fördergelder.",
            f"{g['slug']}/", kopf, inhalt, self.quellen(zusatz))

    def startseite(self):
        def kanton(k):
            if k in KANTON_SEITEN:
                return f'<li><a href="{KANTON_SEITEN[k]}/">{k}<small>{len(self.gem)} Gemeinden</small></a></li>'
            return f"<li>{k}</li>"
        kopf = ('<div class="start"><h1>Was kostet deine Gemeinde?</h1>'
                '<p class="intro">Strompreis, Steuerfuss, Fördergelder und Handwerker auf einen Blick.</p>'
                + suchfeld(" gross") + "</div>")
        inhalt = ('<h2>Oder wähle deinen Kanton</h2><ul class="kantone">'
                  + "".join(map(kanton, sorted(KANTONE, key=lambda k: k not in KANTON_SEITEN))) + "</ul>"
                  '<p class="mute cap">Erfasst ist bisher der Kanton Luzern. Für die grau geschriebenen Kantone gibt es noch keine Daten.</p>')
        return self.rahmen("gemeindecheck.ch: Strompreis, Steuerfuss und Fördergelder deiner Gemeinde",
                           f"Gemeinde oder PLZ suchen und Strompreis, Steuerfuss, Fördergelder und Handwerker sehen. Alle {len(self.gem)} Gemeinden im Kanton Luzern.",
                           "", kopf, inhalt, self.quellen({}), suche_oben=False)

    def kantonsseite(self):
        kreise = {}
        for g in self.gem.values():
            kreise.setdefault(g["wahlkreis"], []).append(g)
        listen = "".join(
            f'<h3 class="kreis">{e(k)}</h3><ul class="liste">'
            + "".join(f'<li><a href="../{g["slug"]}/">{e(g["name"])}</a></li>' for g in sorted(gs, key=lambda g: g["slug"])) + "</ul>"
            for k, gs in sorted(kreise.items()))
        kopf = '<p class="mute"><a href="../">Alle Kantone</a></p><h1>Kanton Luzern</h1>'
        inhalt = (f'<p class="intro">Tippe auf deine Gemeinde.</p><div class="map kanton">{kantonskarte(self.gem)}</div>'
                  '<p class="mute cap">Gemeindegrenzen vereinfacht. Kleine Gemeinden sind nicht beschriftet, du findest sie in der Liste.</p>'
                  f'<h2>Alle {len(self.gem)} Gemeinden nach Wahlkreis</h2>' + listen)
        return self.rahmen("Kanton Luzern: alle Gemeinden im Vergleich | gemeindecheck.ch",
                           f"Strompreis, Steuerfuss, Fördergelder und Handwerker für alle {len(self.gem)} Gemeinden im Kanton Luzern.",
                           "kanton-luzern/", kopf, inhalt, self.quellen({}))

    def datenschutz(self):
        p = self.konf["partner"]
        pws = e(p["kurz"])
        return self.rahmen("Datenschutz | gemeindecheck.ch", "Wie gemeindecheck.ch mit Daten umgeht.", "datenschutz/", "<h1>Datenschutz</h1>",
                           f"""<p>gemeindecheck.ch setzt keine Cookies, misst keine Besuche und bindet keine fremden Dienste ein. Verantwortlich für die Webseite ist der Betreiber gemäss <a href="../impressum/">Impressum</a>.</p>
<h2>Offerten anfragen</h2>
<p>Was du ins Formular eingibst, bleibt in deinem Browser, bis du die E-Mail selbst abschickst. gemeindecheck.ch speichert nichts davon.</p>
<p>Die E-Mail geht an unsere Partnerfirma {e(p["name"])}. {pws} erhält deinen Namen, deine Kontaktdaten, die Adresse des Objekts, dein Vorhaben und deine Wunschbetriebe. {pws} braucht diese Angaben, um Offerten einzuholen und dir den Vergleich zu schicken, und gibt sie dafür an die angefragten Betriebe weiter.</p>
<p>Für diese Angaben ist {pws} verantwortlich. Bei {pws} kannst du Auskunft, Berichtigung oder Löschung verlangen:</p>
<p>{kontakt(p)}</p>
<h2>Aufruf der Webseite</h2>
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
        ab("kanton-luzern/index.html", self.kantonsseite())
        ab("datenschutz/index.html", self.datenschutz())
        if self.konf["impressum"]:
            ab("impressum/index.html", self.rahmen(
                "Impressum | gemeindecheck.ch", "Impressum von gemeindecheck.ch.", "impressum/", "<h1>Impressum</h1>",
                "<p>" + "<br>".join(e(z) for z in self.konf["impressum"]) + "</p>", indexieren=False))
        for nr, g in self.gem.items():
            ab(f"{g['slug']}/index.html", self.gemeinde(nr))
        liste = sorted(([g["name"], g["slug"], g["plz"]] for g in self.gem.values()), key=lambda x: x[1])
        ab("gemeinden.js", "window.GEMEINDEN=" + json.dumps(liste, ensure_ascii=False, separators=(",", ":")) + ";\n")
        adr = self.konf["adresse"]
        ab("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           + "".join(f"<url><loc>{adr}/{p}</loc></url>" for p in ["", "kanton-luzern/"] + [g["slug"] + "/" for g in self.gem.values()]) + "</urlset>\n")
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
            p = (datei.parent / ziel).resolve()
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
