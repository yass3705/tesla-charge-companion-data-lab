#!/usr/bin/env python3
"""Daily reading of the tariff cards operators publish on their own public pages.

One plain request per page. Each card is read on its own: a page that cannot be fetched, or whose
wording no longer matches exactly, yields no tariff and never affects the others. No price is inferred.
"""
import argparse, collections, concurrent.futures, datetime, hashlib, html, io, json, re, ssl, subprocess, threading, time, urllib.error, urllib.parse, urllib.request, zipfile
from pathlib import Path
import french_public_networks as networks

SOURCE = "EU:official_tariff_cards"
UA = {"User-Agent": "Mozilla/5.0 (compatible; tariff-card-reader/1.0)", "Accept": "text/html,application/xhtml+xml"}
LANGUAGE = {"pt": "pt-PT,pt;q=0.9,en;q=0.5", "lu": "fr-LU,fr;q=0.9,en;q=0.5", "it": "it-IT,it;q=0.9,en;q=0.5", "de": "de-DE,de;q=0.9,en;q=0.5", "ch": "de-CH,de;q=0.9,en;q=0.5", "fr": "fr-FR,fr;q=0.9,en;q=0.5", "gb": "en-GB,en;q=0.9", "es": "es-ES,es;q=0.9,en;q=0.5", "be": "fr-BE,fr;q=0.9,en;q=0.5", "nl": "nl-NL,nl;q=0.9,en;q=0.5"}
CAP = 8 * 1024 * 1024
ENBW = "EnBW mobility+ AG und Co.KG"
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def text(page):
    page = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1\s*>", " ", page)
    page = re.sub(r"(?s)<!--.*?-->", " ", page)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def strings(value):
    """Every text of a page model, in order. Some sites draw the page from this public JSON."""
    if isinstance(value, str):
        return value
    return " ".join(map(strings, value.values() if isinstance(value, dict) else value)) if isinstance(value, (dict, list)) else ""


def rich_text(page):
    """Texts of the page model a site embeds in its own HTML, in order."""
    model = json.loads(re.search(r'(?s)<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page)[1])
    out = []

    def walk(value):
        if isinstance(value, dict):
            if value.get("nodeType") == "text":
                out.append(value.get("value") or "")
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)
    walk(model)
    return " ".join(out)


def script_text(script):
    """Sentences of a page drawn by its own script."""
    return " ".join(json.loads('"' + re.sub(r"\\x([0-9a-fA-F]{2})", r"\\u00\1", m) + '"') for m in re.findall(r'"((?:[^"\\\n]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4}|\\x[0-9a-fA-F]{2})*)"', script) if " " in m)


def eze_words(script):
    """The price of eze.network's page and its English labels, as the visitor reads them."""
    kwh, = one(r'children:"(\d,\d\d€)"', script)
    label = lambda name, start: one(rf'"pricing\.{name}":"({start}[^"]*)"', script)[0]
    return " ".join([kwh, one(r'"pricing\.price\.kwh":"(/kWh)"', script)[0] + " +", label("day.title", "Charging"), label("day.time", "Start between"), label("night.title", "Charging"), label("night.time", "Start between"), label("disclaimer", "All listed")])


def sheet_words(raw):
    """Cells of the first sheet of a workbook, row by row."""
    book = zipfile.ZipFile(io.BytesIO(raw))
    part = lambda name: book.open(name).read(CAP).decode("utf-8")
    words = lambda xml: html.unescape("".join(re.findall(r"<(?:\w+:)?t(?: [^>]*)?>([^<]*)</(?:\w+:)?t>", xml)))
    shared = [words(x) for x in re.findall(r"(?s)<si>(.*?)</si>", part("xl/sharedStrings.xml"))] if "xl/sharedStrings.xml" in book.namelist() else []
    out = []
    for attributes, cell in re.findall(r"(?s)<c\b([^>]*[^/>])>(.*?)</c>", part("xl/worksheets/sheet1.xml")):
        value = re.search(r"<v>([^<]*)</v>", cell)
        out.append(shared[int(value[1])] if value and 't="s"' in attributes else words(cell) if 't="inlineStr"' in attributes else value[1] if value else "")
    return re.sub(r"\s+", " ", " ".join(out)).strip()


def price(value, low=0.1, high=2.0):
    number = round(float(value.replace(",", ".")), 4)
    if not low <= number <= high:
        raise ValueError(f"price out of range: {value}")
    return number


def fee(value):
    return price(value, 0.01, 1.0)


def one(pattern, body):
    """Every occurrence on the page must say the same thing."""
    found = {m.groups() for m in re.finditer(pattern, body)}
    if len(found) != 1:
        raise ValueError(f"{len(found)} readings for {pattern[:60]!r}")
    return found.pop()


def plenitude_it(t):
    tier = lambda name, tail: one(r"PAY PER USE " + name + r" (\d,\d\d)€/kWh\* \*Tariffa variabile in base alla stazione In Italia Ricarica in corrente " + tail + r" (\d+) minuti di sosta gratuita", t)
    rows = {"quick": tier("Quick", r"alternata \(AC\) fino a 22kW"), "fast": tier("Fast", r"continua \(DC\) fino a 75kW"),
            "fast_plus_ultrafast": tier(r"Fast\+ / Ultra Fast", r"continua \(DC\) maggiore o uguale a 75kW")}
    fees = one(r"sulle colonnine Quick \(AC fino a 22kW\) pari a (\d,\d\d)€/min \(la tariffa non si applica nella fascia (23)-(7)\), sulle colonnine Fast \(DC fino a 75kW\) "
               r"pari a (\d,\d\d)€/min \(H24\) e sulle colonnine Fast\+ e Ultrafast \(DC oltre 75kW\) pari (?:a )?(\d,\d\d)€/min \(H24\)", t)
    if "Le prese AC su colonnine Fast, Fast+ e Ultra Fast seguono la tariffa della colonnina" not in t:
        raise ValueError("column rule changed")
    out = {k: {"pricePerKwh": price(p), "graceMinutes": int(g), "eurPerMinute": fee(f)} for (k, (p, g)), f in zip(rows.items(), (fees[0], fees[3], fees[4]))}
    out["quick"]["exemptLocalWindows"] = [{"start": "23:00", "end": "07:00"}]
    return out


def enel_it(t):
    grid = re.compile(r"Giorno Notte 0?7:00-19:59 20:00-6:59 (\d,\d\d) (\d,\d\d) €/kWh €/kWh")

    def plan(title):
        if t.count(title) != 1:
            raise ValueError(f"Enel plan {title!r} not found once")
        body = t[t.index(title):][:1100]
        at = [body.find(k) for k in ("quick AC fino a 43 kW", "fast DC 43 kW-99 kW", "ultra fast HPC >99 kW")]
        rows = grid.findall(body)[:3]
        if len(rows) != 3 or min(at) < 0 or at != sorted(at):
            raise ValueError("Enel plan layout changed")
        return {k: {"day": price(d), "night": price(n)} for k, (d, n) in zip(("AC", "DC", "HPC"), rows)}
    basic = plan("Tariffa a consumo Ricarica")
    out = {"dayStart": "07:00", "nightStart": "20:00", "basic": basic}
    for key, name in (("super", "PlugAndGo Super"), ("explorer", "PlugAndGo Explorer")):
        cut, monthly = one(name + r" Sconto di (0,\d\d)€ su tariffa Basic e prenotazioni illimitate\.? (\d+(?:,\d\d)?) ?€/mese", t)
        found = plan(name + " Sconto di")
        # The advertised discount and the printed prices must agree.
        if any(abs(basic[k][w] - fee(cut) - found[k][w]) > 1e-9 for k in basic for w in ("day", "night")):
            raise ValueError(f"{name}: discount and prices disagree")
        out[key] = {**found, "monthlyFeeEur": price(monthly, 1, 60)}
    return out


def duferco_it(t):
    pair = r" (\d,\d\d)€/kWh su Quick/Fast e (\d,\d\d)€/kWh su Ultra Fast"
    peak = one(r"da lunedì a sabato 08:00-12:00 e 15:00-22:00" + pair, t)
    low = one(r"da lunedì a sabato 12:00-15:00 e 22:00-08:00" + pair, t)
    if one(r"Domenica e festivi" + pair, t) != low or "fascia con prezzo maggiore" not in t:
        raise ValueError("Duferco calendar changed")
    return {k: {"peak": price(peak[i]), "offPeak": price(low[i])} for i, k in enumerate(("quick_fast_le_100kw", "ultra_fast_gt_100kw"))}


def freetox_it(t):
    row = one(r"AC: €(\d,\d\d)/kWh DC: €(\d,\d\d)/kWh HPC: €(\d,\d\d)/kWh", t)
    return dict(zip(("AC", "DC", "HPC"), map(price, row)))


def neogy_it(t):
    rest = one(r"excluding South Tyrol .{0,60}?Neogy Quick alternating current (\d,\d\d) €/kWh Neogy Fast direct current (\d,\d\d) €/kWh Neogy Hyper direct current (\d,\d\d) €/kWh", t)
    home = one(r"stations in South Tyrol .{0,60}?Neogy Quick alternating current (\d,\d\d) €/kWh Neogy Fast and Hyper direct current (\d,\d\d) €/kWh", t)
    return dict(zip(("OTHER_ITALY_QUICK", "OTHER_ITALY_FAST", "OTHER_ITALY_HYPER", "SOUTH_TYROL_QUICK", "SOUTH_TYROL_DC"), map(price, rest + home)))


def enbw_de(t):
    row = lambda k: one(k + r": (\d\d) ct/kWh \| Blockiergebühr nach (\d+) min Anschlussdauer: (\d\d) ct/min", t[t.index("Für das Ad-hoc-Laden an EnBW-Ladestationen gelten aktuell folgende Preise"):][:400])
    return {k: {"pricePerKwh": price(str(int(p) / 100)), "afterMinutes": int(m), "eurPerMinute": fee(str(int(f) / 100))} for k in ("AC", "DC") for p, m, f in [row(k)]}


def migrol_ch(t):
    rows = dict(re.findall(r"M-Charge < (\d+) kW CHF (0\.\d\d)", t))
    if set(rows) != {"22", "64", "200", "400"}:
        raise ValueError("Migrol tiers changed")
    return {"tiers": [{"maxKw": int(k), "pricePerKwh": price(rows[k])} for k in sorted(rows, key=int)]}


def evpass_ch(t):
    start, slow, mid, fast = one(r"um den Ladevorgang zu starten\. ≤ 22kW CHF (\d\.\d\d) \+ (0,\d\d) / kWh ≤ 80kW CHF (0\.\d\d) / kWh > 80kW CHF (0\.\d\d) / kWh", t)
    return {"tiers": [{"maxKw": 22, "pricePerKwh": price(slow), "sessionFee": price(start, 0.1, 5)}, {"maxKw": 80, "pricePerKwh": price(mid)}, {"maxKw": 1000, "pricePerKwh": price(fast)}]}


def fastned_ch(t):
    return {"direct": price(one(r"CHF (0\.\d\d) in Switzerland", t)[0]), "gold": price(one(r"\(CHF (0\.\d\d) per kWh in Switzerland\)", t)[0])}


def lidl_ch(t):
    plus = one(r"mit Lidl Plus beträgt\*\*: AC: (0\.\d\d) CHF DC: (0\.\d\d) CHF", t)
    web = one(r"webbasierte Laden beträgt\*\*: AC: (0\.\d\d) CHF DC: (0\.\d\d) CHF", t)
    return {"direct": dict(zip(("AC", "DC"), map(price, web))), "plus": dict(zip(("AC", "DC"), map(price, plus)))}


def move_ch(t):
    """'From' prices: the time supplement is printed for DC only."""
    ac, dc, late = one(r"AC [Aa]b CHF (0\.\d\d) DC [Aa]b CHF (0\.\d\d) \+ CHF (0\.\d\d) / Min\. ab der 61 Minute", t)
    return {"AC": {"fromPricePerKwh": price(ac)}, "DC": {"fromPricePerKwh": price(dc), "afterMinutes": 60, "perMinute": fee(late)}}


def ewego_de(t):
    return {"pricePerKwh": price(one(r"EWE Go-Ladestation (0,\d\d) € / kWh Partner-Ladestation", t)[0])}


def cents(value):
    return price(str(int(value) / 100))


def ewego_adhoc_de(t):
    """Card or QR code at the charger, without contract: AC and DC alike."""
    return {"pricePerKwh": price(one(r"Der Preis beträgt aktuell (0,\d\d) ?(?:Euro|€) ?/ ?kWh", t)[0])}


def aldisued_de(t):
    """The class of the whole station decides, its AC sockets included."""
    slow, mid, fast = one(r"Normal-Ladestation:? (\d\d) ct/kWh Schnell-Ladestation bis 50 ?kW Nennleistung:? (\d\d) ct/kWh Ultraschnell-Ladestation ab 150 ?kW Nennleistung:? (\d\d) ct/kWh", t)
    return {"upTo22": cents(slow), "upTo50": cents(mid), "from150": cents(fast)}


def pfalzwerke_de(t):
    ac, dc = one(r"Preise für das Ad-Hoc-Laden an Pfalzwerke Ladestationen AC: (\d\d) Cent/kWh\*? DC: (\d\d) Cent/kWh", t)
    return {"ac": cents(ac), "dcUpTo50": cents(dc), "dcOver50": cents(dc)}


def late(kinds, after, rate, start=None, end=None):
    clock = lambda h: f"{int(h):02d}:00"
    return {"kinds": kinds, "afterMinutes": int(after), "eurPerMinute": fee(rate), "from": clock(start), "to": clock(end)}


def ewego_late_de(t):
    """No blocking fee at its own chargers, whatever the means of payment."""
    one(r"An EWE Go-Ladepunkten zahlst du weiterhin (keine) Blockiergebühr", t)
    return {"late": []}


def berlinerstadtwerke_de(t):
    t = t.replace("\u00ad", "")  # The page hyphenates some words invisibly.
    after, rate = one(r"Blockiergebühr pro Minute ab der (\d+)\. Minute \(bzw\. nach \d+ Stunden\) an AC ?-Ladestationen ?\*\* (0,\d\d) ?€", t)
    free, back = one(r"wird zwischen (\d{1,2}):00 und (\d{1,2}):00 Uhr keine Blockiergebühr berechnet", t)
    return {"late": [late(["AC"], after, rate, back, free)]}


def swbbonn_de(t):
    rate, first, start, end = one(r"AC- und DC50-Ladestationen Energiepreis: 0,\d\d ?€/kWh Blockierentgelt: (0,\d\d) ?€/min ab der (\d+)\. Minute nach Beginn des Ladevorgangs, zwischen (\d\d):00 Uhr und (\d\d):00 Uhr", t)
    return {"late": [late(["AC", "DC"], int(first) - 1, rate, start, end)]}


def nergie_de(t):
    rate, after = one(r"Blockiergebühr: (\d+) ct/Min\. ab (\d+) Minuten \(Normalladen\)", t)
    free, back = one(r"Zwischen (\d\d):00 und (\d\d):00 Uhr wird keine Blockiergebühr an AC-Ladesäulen erhoben", t)
    return {"late": [late(["AC"], after, f"0,{int(rate):02d}", back, free)]}


def rewag_de(t):
    rate, start, end, first = one(r"Direktzahlung 0,\d+ ?€/kWh zzgl\. Blockadegebühr ?\* (0,\d+) ?€/Min \(zwischen (\d\d):00 und (\d\d):00 Uhr, ab (\d+)\. Minute Standzeit\)", t)
    return {"late": [late(["AC", "DC"], int(first) - 1, rate, start, end)]}


def newenergie_de(t):
    """Each tier is printed twice: with registration, then without."""
    out = {}
    for tier, title, minutes in (("ac", "Normalladen bis 22 kW", 240), ("dcUpTo50", "Schnellladen bis 50 kW", 90), ("dcOver50", r"Ultra-Schnellladen (?:über|ab) 50 kW", 60)):
        cell = title + r" (\d\d) ct/kWh Blockiergebühr: (\d+) ct/min nach (\d+) Minuten"
        kwh, late, after = one(cell + r" (?:\(zwischen [^)]{5,40}\) )?" + cell, t)[3:]
        if int(after) != minutes:
            raise ValueError(f"{tier}: fee after {after} minutes")
        out[tier] = {"pricePerKwh": cents(kwh), "afterMinutes": int(after), "eurPerMinute": fee(str(int(late) / 100))}
    return out


def sachsenenergie_de(t):
    return {"pricePerKwh": cents(one(r"Ad-hoc-Laden ohne Vertrag per StromTanken-App oder Kreditkarte (\d\d) ct/kWh an SachsenEnergie Ladesäulen AC & DC Jetzt App downloaden keine Vertragsbindung Zugang per App, Debit- oder Kreditkarte keine Blockiergebühr", t)[0])}


def deer_de(t):
    kwh, late, first, cap = one(r"Ad-hoc Ladetarif AC \+ DC Strompreis (0,\d\d)€ / kWh Blockiergebühr\* (0,\d\d)€ / Min\. \(\*ab Min\. (\d+) nach Beginn des Ladevorgangs, max\. (\d+)€\)", t)
    return {"pricePerKwh": price(kwh), "afterMinutes": int(first) - 1, "eurPerMinute": fee(late), "capEur": price(cap, 1, 100)}


def aral_de(t, today=None):
    """Price at the charger for card, QR code or app without contract, with the change the page announces, if any.
    After a change the page keeps the old grid for a while, under its last day."""
    if "dem Zahlen per Kreditkarte oder QR-Code fällt keine Standzeitgebühr an" not in t:
        raise ValueError("idle fee wording changed")
    head = r"Ladesäulentarif Klassik-Tarif Extra-Tarif ADAC e-Charge Tarif Kreditkarte, QR-Code oder Aral pulse App ohne Registrierung bzw\. Tarif .{0,300}?"
    rest = r" €/kWh(?: 0,\d\d €/kWh){3} "
    table = head + r"DC-Ladesäule mit über 50 kW Ladeleistung (0,\d\d)" + rest + r"DC-Ladesäule mit 50 kW Ladeleistung oder weniger (0,\d\d)" + rest + r"AC- ?Ladesäule mit 22 kW Ladeleistung oder weniger (0,\d\d)" + rest
    found = [(m.start(), dict(zip(("dcOver50", "dcUpTo50", "ac"), map(price, m.groups())))) for m in re.finditer(table, t)]
    changes = [(m.start(), "-".join(reversed(m[1].split(".")))) for m in re.finditer(r"Neue Ladepreise ab (\d\d\.\d\d\.\d{4})", t)]
    ended = [(m.start(), "-".join(reversed(m[1].split(".")))) for m in re.finditer(r"Preise gültig bis zum (\d\d\.\d\d\.\d{4}) (?=Ladesäulentarif )", t)]
    if len(ended) == 1 and len(found) == 2 and not changes and found[0][0] < ended[0][0] < found[1][0] and ended[0][1] < (today or datetime.date.today().isoformat()):
        return found[0][1]
    if ended or len(found) != 1 + len(changes) or len(changes) > 1 or changes and not found[0][0] < changes[0][0] < found[1][0]:
        raise ValueError(f"{len(found)} price tables and {len(changes)} announcements")
    return {**found[0][1], **({"next": {"from": changes[0][1], **found[1][1]}} if changes else {})}


def shell_fr(t):
    """Bank card without any fee; the operator's own card adds its transaction fee."""
    own, own_ac, bank, bank_ac = one(r"Bornes de recharge ultra-rapides \(>50 kW\) Bornes de recharge standards \(7-22 kW\) Carte de recharge Shell Recharge (0[.,]\d\d) (0[.,]\d\d) Carte bancaire (0[.,]\d\d) (0[.,]\d\d)", t)
    late = one(r"carte de Shell Recharge, des frais de transaction de (0,\d\d) ?€ s.appliquent", t)[0]
    return {"dcOver50": price(own), "ac": price(own_ac), "bankDcOver50": price(bank), "bankAc": price(bank_ac), "cardSessionFeeEur": fee(late)}


def fastned_fr(t):
    """One page for every country, in the money of each."""
    names = {"BE": ("€", "en Belgique"), "CH": ("CHF", "en Suisse"), "DE": ("€", "en Allemagne"), "ES": ("€", "en Espagne"), "FR": ("€", "en France"), "GB": ("£", "au Royaume-Uni"),
             "IT": ("€", "en Italie"), "NL": ("€", "aux Pays-Bas")}
    [cut] = one(r"Bénéficiez de (\d+) ?% de réduction sur le prix standard sans frais supplémentaires via l.appli Fastned", t)
    fees = {"€": one(r"Zone euro : (\d+,\d\d) ?€", t)[0], "CHF": one(r"Suisse : CHF ?(\d+,\d\d)", t)[0], "£": one(r"Royaume-Uni : £ ?(\d+,\d\d)", t)[0]}
    rows = {}
    for code, (unit, place) in names.items():
        direct = price(one(r"Prix ?standard " + unit + r" (0,\d\d) " + place, t)[0])
        rows[code] = {"direct": direct, "app": round(direct * (100 - int(cut)) / 100, 4), "gold": price(one(r"\(" + unit + r" (0,\d\d) par kWh " + place + r"\)", t)[0]),
                      "goldMonthly": price(fees[unit], 1, 60)}
    return rows


def osprey_gb(t):
    """One contactless price per speed; the application has the same day and night prices everywhere."""
    pence = r"(\d\d)p ?/ ?kWh "
    ultra, rapid, app, start, end, saver, evening, morning = one(
        "Ultra-Rapid " + pence + "On contactless Rapid " + pence + "On contactless Osprey App or Go " + pence + r"Every day (\d{1,2})am ?- ?(\d{1,2})pm Overnight Saver Rate " + pence
        + r"Every night (\d{1,2})pm ?- ?(\d{1,2})am\. Only in Osprey App or Go", t)
    one("(Prices include VAT)", t)
    one("(No overstay fees or idle fees)", t)
    if (start, end) != (morning, evening):
        raise ValueError("the day and the night do not meet")
    clock, pound = lambda hour, noon=0: f"{int(hour) + noon:02d}:00", lambda pence: price(f"0.{pence}")
    return {"contactless": {"ultraRapid": pound(ultra), "rapid": pound(rapid)},
            "app": [{"from": clock(start), "to": clock(end, 12), "kwh": pound(app)}, {"from": clock(evening, 12), "to": clock(morning), "kwh": pound(saver)}]}


def repsol_es(t):
    """Pay per charge, without a subscription. The rapid price is a "from" price."""
    found = [price(p) for p in one(r"Conoce nuestras tarifas: Recarga normal: (0,\d\d) ?€/kWh Recarga rápida ?: desde (0,\d\d) ?€/kWh Recarga ultrarrápida ?: (0,\d\d) ?€/kWh", t)]
    if not found[0] < found[1] < found[2]:
        raise ValueError("a faster charge is not dearer")
    return dict(zip(("normal", "rapid", "ultraRapid"), found))


def bppulse_fr(t):
    tier = lambda name, power: price(one(name + r" • \(" + power + r"kW\) € ?/ ?kWh (0,\d\d)", t)[0])
    one(r"(comprennent toutes taxes comprises \(TTC\) et ne comprennent pas la facturation à l.heure)", t)
    return {"upTo44": tier("Standard", "0-44"), "from45To149": tier("Rapide", "45-149"), "from150To400": tier("Ultra-rapide", "150-400")}


def iecharge_fr(t):
    return {"pricePerKwh": price(one(r"FR Chargement haute puissance - jusqu.à 320 kW - (0[.,]\d\d) EUR/kWh", t)[0])}


def pluginn_fr(t):
    intense, basic, bank = one(r"(0,\d\d) ?€ / kWh.{0,40}?via charge pass - INTENSE.{0,60}?(0,\d\d) ?€ / kWh.{0,40}?via charge pass - BASIC.{0,60}?(0,\d\d) ?€ / kWh", t)
    late = one(r"au-delà d.1 heure de stationnement : (0,\d\d) ?€/min", t)[0]
    return {"direct": price(bank), "basic": price(basic), "intense": price(intense), "afterMinutes": 60, "eurPerMinute": fee(late)}


def ionity_fr(t):
    """Lowest French prices ("À partir de"): the ones outside motorways. The plans are the monthly ones, sold to new customers."""
    power_fee, motion_fee, app, direct, power, motion, tail = one(
        r"blocking-fee-text France 0\.\d\d €/kWh \S+ €(\d+\.\d\d) prix mensuel de l.électricité €.{0,120}? Power 0\.\d\d €/kWh motion-kwh-price €(\d+\.\d\d) prix mensuel du mouvement €.{0,120}? Motion "
        r"(0\.\d\d) €/kWh prix en kwh-go (0\.\d\d) €/kWh prix direct en kWh 0\.\d\d €/kWh power-annual-kwh-price (0\.\d\d) €/kWh power-monthly-kwh-price 0\.\d\d €/kWh motion-annual-kwh-price "
        r"(0\.\d\d) €/kWh motion-monthly-kwh-price (.{0,260})", t)
    rate, after, start, end, cap = one(r"^Vrai Réduction \? Des frais d.occupation peuvent s.appliquer : (0,\d\d) EUR/min à partir de (\d+) min actuellement \(pour une recharge débutant entre (\d\d?)h-(\d\d?)h; plafond de (\d+) EUR\)", tail)
    found = [price(p) for p in (power, motion, app, direct)]
    if not found[0] < found[1] < found[2] < found[3]:
        raise ValueError("a dearer plan does not charge at a lower price")
    return {"direct": found[3], "app": found[2], "plans": {"motion": {"kwh": found[1], "monthlyEur": price(motion_fee, 1, 60)}, "power": {"kwh": found[0], "monthlyEur": price(power_fee, 1, 60)}},
            "late": {"afterMinutes": int(after), "eurPerMinute": fee(rate), "startedBetween": [f"{int(start):02d}:00", f"{int(end):02d}:00"], "maximumEur": int(cap)}}


IONITY = {"BE": "Belgique", "CH": "Suisse", "DE": "Allemagne", "ES": "Espagne", "GB": "Royaume-Uni", "IT": "Italie", "NL": "Pays-Bas", "PT": "Portugal"}


def ionity_abroad(t):
    """The same page for the other countries of the application: lowest prices ("À partir de") and monthly plans, each in its own currency."""
    out = {}
    for country, name in IONITY.items():
        body, = one(rf"blocking-fee-text {name} (\S+ ?\S* puissance-kwh-prix .*?plafond de [^)]*\))", t)
        money = {"CH": "CHF", "GB": "GBP"}.get(country, "EUR")
        amount, pence = {"EUR": r"€(\d+\.\d\d)", "CHF": r"(\d+\.\d\d) CHF", "GBP": r"£(\d+\.\d\d)"}[money], money == "GBP"
        unit = {"EUR": r"(\d\.\d\d) € ?/kWh", "CHF": r"(\d\.\d\d) CHF/kWh", "GBP": r"(\d\d)p/kWh"}[money]
        read = lambda label: price(("0." if pence else "") + one(rf"{unit} {label}(?= |$)", body)[0])
        power, motion, app, direct = (read(label) for label in ("power-monthly-kwh-price", "motion-monthly-kwh-price", "prix en kwh-go", "prix direct en kWh"))
        if not power < motion < app < direct:
            raise ValueError(f"IONITY {country}: a dearer plan does not charge at a lower price")
        rate, after, start, end, cap = one(r"Des frais d.occupation peuvent s.appliquer : \D?(0,\d\d) ?(?:EUR|CHF|GBP|£)?/min à partir de (\d+) min actuellement \(pour une recharge débutant entre (\d\d?)h-(\d\d?)h; plafond de \D?(\d+(?:,\d\d)?) ?(?:EUR|CHF|GBP|£)?\)", body)
        out[country] = {"currency": money, "direct": direct, "app": app,
                        "plans": {"motion": {"kwh": motion, "monthly": price(one(rf"{amount} prix mensuel du mouvement", body)[0], 1, 60)}, "power": {"kwh": power, "monthly": price(one(rf"{amount} prix mensuel de l.électricité", body)[0], 1, 60)}},
                        "late": {"afterMinutes": int(after), "perMinute": fee(rate), "startedBetween": [f"{int(start):02d}:00", f"{int(end):02d}:00"], "maximum": float(cap.replace(",", "."))}}
    return out


def izivia_mamp_fr(t):
    ac, dc = one(r"proposée avec (0,\d\d) ?€/KWh pour la charge classique AC en 22 ?kW et (0,\d\d) ?€/kWh pour la charge rapide 24 ?kW DC", t)
    return {"ac22": price(ac), "dc24": price(dc)}


def ubitricity_fr(t):
    ac, dc = one(r"Bornes 22 kW \(AC\) : (0,\d\d) € / kWh \(TTC\) Bornes 50 à 150 kW \(DC\) : (0,\d\d) € / kWh \(TTC\)", t)
    start = one(r"Un frais de connexion de (\d,\d\d) € par session est appliqué uniquement sur les stations de recharge AC", t)[0]
    return {"ac": price(ac), "dc": price(dc), "acSessionFeeEur": price(start, 0.1, 5)}


def totalenergies_fr(t):
    """Station-service grid: each cell gives the former price then the one now in force."""
    old_low, low, old_high, high = one(r"de (0,\d\d) ?€ ?/ ?kWh à (0,\d\d) ?€ ?/ ?kWh \(jusqu.à 50 kW\) de (0,\d\d) ?€ ?/ ?kWh à (0,\d\d) ?€ ?/ ?kWh \(supérieur à 50 kW\)", t)
    late = one(r"au-delà de 45 minutes consécutives de connexion à une borne, des frais d.occupation de (0,\d\d) ?€ TTC ?/ ?minute", t)[0]
    held = one(r"Sur (6) stations à Dijon et Toulouse \(hors RRN\), les prix sont maintenus à (0,\d\d) ?€ ?/ ?kWh", t)[1]
    names = re.findall(r"Relais ([^()]{3,40}?) \(hors RRN\)", t)
    if len(names) != 6 or not price(old_low) <= price(low) < price(high) or not price(old_high) <= price(high):
        raise ValueError(f"grid no longer reads as an evolution: {names}")
    return {"upTo50": price(low), "over50": price(high), "afterMinutes": 45, "eurPerMinute": fee(late), "keptAt": price(held), "keptStations": sorted(names)}


def totalenergies_promo_fr(t):
    """Reduced prices of the stations named in three linked documents, recognised by their digest."""
    happy = one(r"Tarif public de (0,\d\d) ?€ TTC/kWh applicable tous les jours de 14h à 18h sur l.ensemble des bornes des stations participantes, au lieu du prix barré de (0,\d\d) ?€", t)
    night = one(r"Tarif public de (0,\d\d) ?€ TTC/kWh applicable tous les jours de 22h à 6h sur l.ensemble des bornes des stations participantes, au lieu du prix barré de (0,\d\d) ?€", t)
    always = one(r"Tarif public de (0,\d\d) ?€ TTC/kWh applicable sur l.ensemble des bornes des stations participantes, au lieu du prix barré de (0,\d\d) ?€", t)
    one(r"(Le tarif affiché au moment du lancement de la recharge est appliqué pendant toute la durée de la session)", t)
    late = one(r"Au-delà de 45 minutes de connexion à une borne, des frais de rotation de (0,\d\d) ?€ TTC/minute s.appliquent", t)[0]
    [usual] = {happy[1], night[1], always[1]}
    lists = dict(re.findall(r"\[linked document (\S+) ([0-9a-f]{64})\]", t))
    if len(lists) != 3:
        raise ValueError(f"{len(lists)} station lists")
    return {"usual": price(usual), "afternoon": {"start": "14:00", "end": "18:00", "pricePerKwh": price(happy[0])}, "night": {"start": "22:00", "end": "06:00", "pricePerKwh": price(night[0])},
            "always": price(always[0]), "afterMinutes": 45, "eurPerMinute": fee(late), "stationLists": lists}


def totalenergies_zen_fr(t):
    monthly, cut, least = one(r"Option ZEN » à (\d,\d\d) ?€ TTC/mois, sans engagement et tacitement reconductible\. La remise de (\d\d) ?% sera applicable immédiatement sur le prix public de la recharge "
                              r"effectuée sur les bornes haute puissance \(d.au moins (\d\d) ?kW\) à la marque TotalEnergies en France métropolitaine \(hors Corse\)", t)
    return {"monthlyEur": price(monthly, 1, 20), "discountPercent": int(cut), "fromKw": int(least)}


def grid(*tiers, currency="EUR", **plans):
    """The common shape of an operator grid: read by one single program whatever the country."""
    zones = {"all": list(tiers)} if "kind" in tiers[0] else tiers[0]
    return {**networks.network(zones, **plans), "currency": currency}


def blocks(page):
    """The page of Allego holds one table per country, told apart only by its anchor."""
    names = dict(re.findall(r"\[anchor (\d+)\].{0,60}?Showing prices for ([A-Z][a-z]+(?: Kingdom)?)", text(re.sub(r'<a [^>]*#pricing-(\d+)"[^>]*>', r"[anchor \1] ", page))))
    parts = re.split(r'id="pricing-(\d+)"', page)
    if len(names) < 5 or sorted(names) != sorted(parts[1::2]):
        raise ValueError(f"countries and tables disagree: {names} {parts[1::2]}")
    end = "Charge and pay as you go No app or card required"
    out = []
    for ident, body in zip(parts[1::2], parts[2::2]):
        words = text(body.split(">", 1)[-1])
        out.append(f"[{names[ident]}] {words[:words.rindex(end) + len(end)]}")
    return " ".join(out)


def allego(country):
    """Allego's standard rates. Occupancy fees are only given station by station: they are said to be unknown."""
    def read(t):
        body, = one(rf"\[{country}\] ([^\[]*)", t)
        tiers = {}
        for who, title, tail in (("plus", "Allego Plus", r"(9\.99) €/month App required"), ("app", "Allego Smart", "(Free) subscription in App App required"), ("direct", "Pay as you go", "(Charge) and pay as you go No app or card required")):
            row = body.split(title, 1)[1]
            row = row[:min([row.find(x) for x in ("Allego Smart", "Pay as you go") if x in row and x != title] or [len(row)])]
            for name, tier in (("Ultrafast up to 400kW", ("DC", 50, 400)), ("Fast up to 50 kW", ("DC", 20, 50)), ("Regular up to 22 kW", ("AC", 0, 22.2))):
                found = re.findall(rf"{name} (\d\.\d\d)( – \d\.\d\d)? €/kWh {tail}", row)
                if len(found) != row.count(name) or len(found) > 1:
                    raise ValueError(f"Allego {country}: {title} {name}")
                if found and not found[0][1]:  # A range is no price.
                    tiers.setdefault(tier, {})[who] = networks.terms(price(found[0][0]), afterUnknown=True)
        if ("DC", 50, 400) not in tiers or any("direct" not in p for p in tiers.values()):
            raise ValueError(f"Allego {country}: no direct price")
        return grid(*(networks.tier(*tier, **prices) for tier, prices in tiers.items()), plus={"monthlyEur": 9.99})
    return read


def interparking_be(t):
    member, start, kwh, minute = one(r"Avec la Pcard\+ Frais d'activation Gratuit¹ Frais de chargement €(\d\.\d\d)/kWh Frais de connection Gratuit¹ Sans la Pcard\+ Frais d'activation €(\d\.\d\d)¹ Frais de chargement €(\d\.\d\d)/kWh Frais de connection €(\d\.\d\d)/min¹ ²", t)
    odd = one(r"¹ Sauf Parking Oudean NV: Frais d[’']activation (\d) €, Coût de la recharge (\d,\d\d) €/kWh, Frais de connexion : (\d,\d\d) €/minute \(avec et sans Pcard\+\)", t)
    if "² Les frais de connection ne sont pas d'application dans les parkings pour voyageurs de Brussels Airport - Zaventem" not in t:
        raise ValueError("Interparking: airport exception changed")
    both = lambda **prices: [networks.tier("AC", 0, 22.2, **prices), networks.tier("DC", 20, 400, **prices)]
    usual, card = networks.terms(price(kwh), sessionFee=price(start), perMinute=fee(minute)), networks.terms(price(member))
    oudean = networks.terms(price(odd[1]), sessionFee=price(odd[0]), perMinute=fee(odd[2]))
    return grid({"all": both(direct=usual, pcard=card), "Brussels Airport": both(direct=networks.terms(price(kwh), sessionFee=price(start)), pcard=card), "Oudean": both(direct=oudean, pcard=oudean)}, pcard={"monthlyEur": 0})


def totalenergies_nl(t):
    """AC prices by concession, tax included; the areas whose price depends on the pole are left out."""
    if "Wij brengen geen blokkeertarieven, kleeftarieven of andere boetetarieven in rekening" not in t:
        raise ValueError("TotalEnergies NL: fees changed")
    ac, dc = one(r"Reguliere laders \(AC\) Laadtarief excl\. btw Laadtarief incl\. btw (.*?) Snelladers \(DC\) Laadtarief excl\. btw Laadtarief incl\. btw (.*?) \*Afdracht", t)
    pair = lambda name, body: price(one(name + r" €(\d,\d\d) €(\d,\d\d)", body)[1])
    lower = one(r"In de volgende gemeentes is het laadtarief €0,01 lager in verband met afspraken over de afdracht: ([^.]*)\.", t)[0]
    south = pair(r"Provincies Zuid-Holland & Zeeland \(regio Zuidwest\)\*", ac)
    names = [n.strip() for n in re.split(r", (?:en )?", lower)]
    if not 5 <= len(names) <= 20:
        raise ValueError("TotalEnergies NL: municipalities changed")
    zone = lambda kind, value: [networks.tier(kind, 0, 44 if kind == "AC" else 400, direct=networks.terms(value))]
    zones = {"Zuidwest": zone("AC", south), "Amsterdam": zone("AC", pair("Gemeente Amsterdam", ac)) + zone("DC", pair("Gemeente Amsterdam", dc)), "Friesland": zone("AC", pair("Provincie Friesland", ac)),
             "Den Haag": zone("DC", pair("Gemeente Den Haag", dc)), "Rotterdam": zone("AC", south) + zone("DC", pair("Gemeente Rotterdam", dc))}
    return {**grid({**zones, **{f"Zuidwest: {n}": zone("AC", round(south - .01, 2)) for n in names}})}


def totalenergies_gb(t):
    """Prices without subscription on the London network; Camden has its own, by lists of streets. The idle fee is said to exist, not given."""
    if "Offer Types Fast (AC 7-22kW) Rapid (DC 50kW) Ultra-rapid (DC 150kW) Resident" not in t or "effective from 16 November 2026" not in t:
        raise ValueError("TotalEnergies UK: columns changed")
    night, day, rapid, ultra = one(r"Pay-As-You-Go / Flexi 8PM[–-]7AM: (\d\d)p/kWh 7AM[–-]8PM: (\d\d)p/kWh (\d\d)p/kWh (\d\d)p/kWh Updated tariffs across charging speed in Camden", t)
    old, new, fast = one(r"Prices applied to all users across charge points in Borough of Camden\. No change to idle fees\. Charging Speed Price \(applicable 24/7\) Fast \(7-22kW\) at V1 stations (\d\d)p/kWh See list of locations below "
                         r"Fast \(7-22kW\) at V2 stations (\d\d)p/kWh See list of locations below Ultra-rapid \(DC 150kW\) (\d\d)p/kWh See list", t)
    lists = one(r"Fast Charging: V1 Station Locations (.*?) Fast Charging: V2 Station Locations (.*?) Rapid Charging: Station Locations (.*?) Sitemap", t)
    codes = [sorted(set(re.findall(r"\b[NEW][A-Z]?\d[\dA-Z]? \d[A-Z]{2}\b", body))) for body in lists]
    if any(len(found) < least for found, least in zip(codes, (60, 30, 5))):
        raise ValueError("TotalEnergies UK: lists of Camden changed")
    slow = lambda **price: networks.tier("AC", 6.9, 22.2, direct=networks.terms(**price, afterUnknown=True))
    quick = lambda over, up, pence: networks.tier("DC", over, up, direct=networks.terms(cents(pence), afterUnknown=True))
    zones = {"all": [slow(hours=[{"from": "07:00", "to": "20:00", "kwh": cents(day)}, {"from": "20:00", "to": "07:00", "kwh": cents(night)}]), quick(40, 60, rapid), quick(99, 200, ultra)],
             "Camden V1": [slow(kwh=cents(old))], "Camden V2": [slow(kwh=cents(new))], "Camden rapid": [quick(99, 200, fast)]}
    return {**grid(zones, currency="GBP"), "postcodes": dict(zip(("Camden V1", "Camden V2", "Camden rapid"), codes))}


def chargebrussels_be(t):
    """Street chargers of the Brussels concession, paid with the application. The rotation fee is only given for the cards of others."""
    kwh, least = one(r"Dans le second cas \(application ChargeEurope\), nous facturons (\d,\d\d) €/kWh \(TVA comprise\) \. Un minimum de (\d) kWh par session de recharge est toujours appliqué", t)
    if "Frais de rotation : 0,06 €/min, applicables après 6 heures de charge et entre 9h00 et 22h00" not in t:
        raise ValueError("Charge.Brussels: rotation fee changed")
    return grid(networks.tier("AC", 0, 22.2, app=networks.terms(price(kwh), minimumKwh=int(least), afterUnknown=True)))


def iplanet_it(t):
    """Application and bank card, at the operator's own stations. Its subscriptions are left out."""
    app, ac = one(r"Pay per use APP (\d,\d\d)€/kWh \(iva inclusa\) DC Sia range 50-150 kW, sia range 150\+kW (\d,\d\d)€/kWh \(iva inclusa\) AC Fino a 22 kW", t)
    bank, = one(r"Pay per use POS (\d,\d\d)€/kWh \(iva inclusa\) DC Qualsiasi potenza Prezzi validi sulle stazioni IPlanet", t)
    return grid(networks.tier("AC", 0, 22.2, app=networks.terms(price(ac))), networks.tier("DC", 49, 1000, app=networks.terms(price(app)), direct=networks.terms(price(bank))))


def fastway_it(t):
    ac, dc = one(r"Tariffe App - POS Colonnine Connettore € / kWh AC Tipo 2 (\d,\d\d) DC CCS Combo 2 (\d,\d\d) \S+ Al termine della ricarica hai a disposizione 60 minuti di parcheggio gratuito\. Successivamente seguirà una tariffa al minuto", t)
    return grid(networks.tier("AC", 0, 22.2, direct=networks.terms(price(ac), afterUnknown=True)), networks.tier("DC", 40, 1000, direct=networks.terms(price(dc), afterUnknown=True)))


def acciona_es(t):
    slow, = one(r"Precio de energía con IVA incluido\. Carga lenta .{0,60}? Tarifa disponible en cargadores de hasta 22 kW de potencia\. (\d,\d\d) €/kWh", t)
    fast, = one(r"Tarifa disponible en cargadores de más de 22 kW de potencia\. (\d,\d\d) €/kWh", t)
    return grid(networks.tier("AC", 0, 22.2, direct=networks.terms(price(slow))), networks.tier("AC", 22.2, 44, direct=networks.terms(price(fast))), networks.tier("DC", 24, 1000, direct=networks.terms(price(fast))))


def pogo_gb(t):
    ac, dc = one(r"AC Tariff £(\d\.\d\d) per kWh Find a Charger DC Tariff £(\d\.\d\d) per kWh", t)
    return grid(networks.tier("AC", 0, 44, direct=networks.terms(price(ac))), networks.tier("DC", 20, 400, direct=networks.terms(price(dc))), currency="GBP")


def electrip_it(t):
    if "chiara, uniforme e valida su tutta la rete italiana" not in t:
        raise ValueError("Electrip: scope changed")
    row = r"AC: (\d,\d\d) €/kWh DC: (\d,\d\d) €/kWh HPC: (\d,\d\d) €/kWh "
    member, other = one("Utenti Registrati " + row + "Utenti Guest AC", t), one("Utenti Guest " + row + r"\*Prezzi IVA inclusa", t)
    # The limit between DC and HPC is not printed: between 75 and 150 kW nothing is claimed.
    return grid(*(networks.tier(kind, over, up, direct=networks.terms(price(b)), app=networks.terms(price(a))) for (kind, over, up), a, b in zip((("AC", 0, 44), ("DC", 20, 75), ("DC", 149, 1000)), member, other)))


def eranovum(country):
    def spain(t):
        if "Estos precios son exclusivos para usuarios de la aplicación de Eranovum" not in t:
            raise ValueError("Eranovum: scope changed")
        rows = [one(name + r" (0,\d\d) €/kWh (0,\d\d) €/kWh", t) for name in (r"Horario solar \(09:00 - 16:00\) Horario nocturno \(16:00 - 09:00\) AC ≤ 22 kW", "DC 30 kW", "DC 50 - 90 kW", "DC 100 - 149 kW", "DC ≥ 150 kW")]
        wait, rate = one(r"DC: (\d\d)min de cortesía, después: (0,\d\d)€/min Estos precios", t)
        after = [{"afterUnknown": True}] + [{"idle": {"graceMinutes": int(wait), "eurPerMinute": fee(rate)}}] * 4
        bands = (("AC", 0, 22.2), ("DC", 25, 30), ("DC", 49, 90), ("DC", 99, 149), ("DC", 149, 400))
        return grid(*(networks.tier(*band, app=networks.terms(hours=[{"from": "09:00", "to": "16:00", "kwh": price(a)}, {"from": "16:00", "to": "09:00", "kwh": price(b)}], **more)) for band, (a, b), more in zip(bands, rows, after)))

    def france(t):
        ac, mid, fast = one(r"Francia Potencia Precio / kWh AC 22 kW (0[.,]\d\d)€ DC 60 kW (0[.,]\d\d)€ DC 120 kW - 200 kW (0[.,]\d\d)€ \*Descarga la app para consultar los precios detallados de cada estación de recarga", t)
        return grid(*(networks.tier(*band, app=networks.terms(price(v), afterUnknown=True)) for band, v in ((("AC", 21, 22.2), ac), (("DC", 59, 60), mid), (("DC", 119, 200), fast))))
    return {"es": spain, "fr": france}[country]


def eze_de(t):
    kwh, day, night = one(r"(0,\d\d)€ /kWh \+ Charging during the day: (\d,\d\d)€ per hour Start between 04:00 - 20:00 Charging at night: (0,\d\d)€ per hour Start between 20:00 - 04:00 All listed prices are inclusive of VAT", t)
    # The hour of plugging in decides for the whole session.
    return {"flat": {"pricePerKwh": price(kwh), "startHours": [{"start": "04:00", "end": "20:00", "eurPerMinute": round(price(day) / 60, 4)}, {"start": "20:00", "end": "04:00", "eurPerMinute": round(price(night) / 60, 4)}]}}


def entega_de(t):
    ac, fifty, more = one(r"Gilt für ENTEGA Ladestationen\. Laden zu fairen Preisen: (0,\d\d) € brutto pro kWh AC \(Wechselstrom\) (0,\d\d) € brutto pro kWh DC \(Gleichstrom\) bei 50 kW Leistung und (0,\d\d) € brutto pro kWh für höhere Leistungen", t)
    slow, hours, fast, minutes = one(r"Blockiergebühr: (0,\d\d) € brutto pro Minute ab (\d) Stunden Standzeit Bei Schnellladern ab 50 kW Leistung (0,\d\d) € brutto pro Minute ab (\d+) Minuten", t)
    one(r"Grundgebühr: (0) €", t)
    quick = {"eurPerMinute": fee(fast), "afterMinutes": int(minutes)}
    return {"ac": {"pricePerKwh": price(ac), "eurPerMinute": fee(slow), "afterMinutes": int(hours) * 60}, "dcUpTo50": {"pricePerKwh": price(fifty), **quick}, "dcOver50": {"pricePerKwh": price(more), **quick}}


def aldinord_de(t):
    """Announced prices of ALDI Nord and ALDI SÜD, from the printed day on."""
    ac, dc, hpc = one(r"Ab dem 1\. Januar 2027 gelten an den Ladestationen von ALDI Nord und ALDI SÜD folgende neue Adhoc-Ladetarife: Laden an AC-Ladestationen: (0,\d\d) €/kWh Laden an DC-Ladestationen: (0,\d\d) €/kWh Laden an HPC-Ladestationen: (0,\d\d) €/kWh", t)
    return {"from": "2027-01-01", "upTo22": price(ac), "upTo50": price(dc), "from150": price(hpc)}


def leipzig_de(t):
    """Regular price, by app or card of the Stadtwerke."""
    rows = {}
    for key, title in (("ac", r"AC-Ladestationen \(reguläres Laden\)"), ("dc", r"DC-Ladestationen \(Schnellladen\)")):
        until, now, start, then = one(title + r" Bruttopreis inkl\. 19 % USt\. Vorteilspreis\*[^V]*? Regulärer Preis bis (31\.12\.26): (\d\d,\d\d) ct/kWh[.,] ab (01\.01\.27): (\d\d,\d\d) ct/kWh Roaming-Preis", t)
        rows[key] = (round(price(now, 10, 90) / 100, 4), round(price(then, 10, 90) / 100, 4))
    tiers = lambda i: {"ac": rows["ac"][i], "dcUpTo50": rows["dc"][i], "dcOver50": rows["dc"][i]}
    return {**tiers(0), "next": {"from": "2027-01-01", **tiers(1)}}


# Car parks of the operator with chargers in the federal register, each with its own page and price.
CONTIPARK = """schwerin/parkhaus-am-schloss zwickau/parkhaus-arcaden giessen/parkhaus-bahnhof-lahnstrasse-p1 giessen/parkhaus-bahnhof-lahnstrasse-p2 ludwigshafen/parkhaus-buergerhof berlin/parkhaus-charite-campus-virchow-klinikum
aachen/parkhaus-grosskoelnstrasse hamburg/parkhaus-hamburger-meile duisburg/parkhaus-hauptbahnhof-duisburger-freiheit-p3 wuppertal/parkhaus-islandufer-sparkasse dortmund/parkhaus-kuckelke aachen/parkhaus-lothringerstrasse
koeln/parkhaus-lungengasse kaiserslautern/parkhaus-lutrinastrasse bielefeld/parkhaus-ritterstrasse wedel/parkhaus-rosengarten-p2-p3 giessen/parkhaus-selters-tor oldenburg/parkhaus-staulinie
berlin/parkhaus-uhland-kant-fasanenstrasse-ukf berlin/parkhaus-wilma berchtesgaden/parkplatz-salzbergwerk celle/parkplatz-zentrum-links duesseldorf/tiefgarage-altstadt-rheinufer hamburg/tiefgarage-am-sandtorkai
solingen/tiefgarage-bachtor-center berlin/tiefgarage-center-am-potsdamer-platz remscheid/tiefgarage-engelspassage frankfurt-am-main/tiefgarage-hauptbahnhof-sued-karlsruher-strasse-p6 koeln/tiefgarage-heumarkt
zwickau/tiefgarage-kornmarkt berlin/tiefgarage-los-angeles-platz muenchen/tiefgarage-marienplatz duesseldorf/tiefgarage-momentum hamburg/tiefgarage-neues-forum-altona muenchen/tiefgarage-oberanger
speyer/tiefgarage-postgalerie koeln/tiefgarage-schildergasse augsburg/parkhaus-ludwigstrasse wuerzburg/parkhaus-neubaustrasse berlin/parkhaus-rathaus-spandau berlin/parkhaus-spandau-altstaedter-ring
potsdam/tiefgarage-luisenplatz hamburg/tiefgarage-radisson-blu hamburg/tiefgarage-elbarkaden hamburg/tiefgarage-wandsbek-quarree-p1 hamburg/parkhaus-w1-wandsbek hamburg/parkhaus-mercado-altona-bahnhof
wiesbaden/tiefgarage-kurhaus stralsund/parkhaus-neuer-markt braunschweig/parkhaus-wallstrasse oldenburg/parkhaus-am-waffenplatz wesel/tiefgarage-groer-markt duisburg/parkhaus-city-duisburg essen/tiefgarage-philharmonie
koeln/parkhaus-am-friesenplatz-alte-wallgasse solingen/tiefgarage-shopping-center-hofgarten solingen/parkhaus-keldersplatz wuppertal/parkhaus-hofaue-city ludwigshafen/tiefgarage-pfalzbau speyer/parkhaus-zentrum-speyer
saarbruecken/parkhaus-hauptbahnhof-bahnhofstrasse-p7 saarbruecken/parkhaus-hauptbahnhof-city-p9 zwickau/parkhaus-centrum halberstadt/parkhaus-zentrum-halberstadt jena/tiefgarage-krautgasse jena/parkhaus-universitaetsklinikum
dueren/parkhaus-stadtcenter dueren/parkhaus-arnoldsweilerstrasse giessen/parkhaus-am-bahnhof-p4""".split()


def contipark_de(t):
    """Price paid at the charger, car park by car park. Parking is billed apart. Some pages print one price per way to pay, then
    the ways in the same order: as many prices as ways, or no price for that car park."""
    parks, silent, ways = [], [], r"Flextarif via E\.ON Drive-App bzw\. Ladekarte|Flextarif via E\.ON Drive-App \(ohne Registrierung\)|Direkte Zahlung an der Ladestation"
    for page, street, code, words in re.findall(r"\[page (\S+)\] \[place (.*?) \| (\d{5})\] (.*?)(?=\[page |$)", t):
        found, paid = [price(x) for x in re.findall(r"je kWh\)? ?(\d,\d\d) ?€", words)], re.findall(ways, words)
        power = re.search(r"Maximale Leistung ?(\d+) ?kW", words)
        if not found or len(found) != len(paid) or paid.count("Direkte Zahlung an der Ladestation") != 1 or not power or "Ladestrom" not in words or "inklusive Mehrwertsteuer" not in words:
            silent.append(page)
            continue
        parks.append({"page": page, "street": street, "postcode": code, "pricePerKwh": found[paid.index("Direkte Zahlung an der Ladestation")], "upToKw": int(power[1])})
    if not parks:
        raise ValueError(f"Contipark: no car park with a price, {len(silent)} pages read")
    return {"withoutPrice": silent, "parks": parks}


def antwerp_be(t):
    """Fast chargers of the city's concession. The usual ones have two prices, by a concession their register does not name."""
    [kwh, stay, wait] = one(r"SNEL\W* Energietarief € ?(\d,\d\d) ?/ ?kWh \(incl\. BTW\) Rotatietarief € ?(\d,\d\d) ?/ ?min\. \(incl\. BTW\) Het rotatietarief treedt automatisch in werking (\d+) minuten nadat uw laadsessie is afgelopen", t)
    return {"zones": {"all": [{"kind": "DC", "over": 50, "upTo": 150, "prices": {"direct": {"kwh": price(kwh), "idle": {"graceMinutes": int(wait), "eurPerMinute": price(stay, .01, 1)}}}}]}, "plans": {}}


def chargy_lu(t):
    """Public network of Luxembourg, by the company its own page names for payment without a contract. One column per period."""
    months = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
    date = r"\d+ ?(?:er)? \w+ \d{4}"

    def day(words):
        number, month, year = re.fullmatch(r"(\d+) ?(?:er)? (\w+) (\d{4})", words).groups()
        return f"{year}-{months.index(month) + 1:02d}-{int(number):02d}"

    def table(title):
        """[(first day, last day or None, price of Chargy, price of SuperChargy)]"""
        period, figure = rf"(?: Prix (?:du {date} au {date}|à partir du {date}))", r"(?: \d\d,\d\d c€/kWh TTC)"
        head, slow, fast = one(rf"{title}({period}{{1,2}}) Chargy Chargy OK({figure}{{1,2}}) SuperChargy SuperChargy OK({figure}{{1,2}})", t)
        days = [[day(d) for d in re.findall(date, words)] for words in re.findall(period, head)]
        rows = [[price(str(round(float(v.replace(",", ".")) / 100, 4))) for v in re.findall(r"\d\d,\d\d", words)] for words in (slow, fast)]
        if {len(days)} != {len(r) for r in rows} or [d for pair in days for d in pair] != sorted(d for pair in days for d in pair):
            raise ValueError("Chargy: periods and prices disagree")
        return [(d[0], d[1] if len(d) > 1 else None, a, b) for d, a, b in zip(days, *rows)]
    badge, direct = table(r"Les tarifs suivants sont appliqués sur les bornes publiques Chargy et SuperChargy sur le territoire national\."), table("Nos tarifs au Luxembourg en paiement ad hoc")
    if [r[:2] for r in badge] != [r[:2] for r in direct]:
        raise ValueError("Chargy: the periods differ")
    found = [{"from": d[0], **grid(networks.tier("AC", 0, 50, direct=networks.terms(d[2]), app=networks.terms(b[2])), networks.tier("DC", 50, 1000, direct=networks.terms(d[3]), app=networks.terms(b[3])))} for d, b in zip(direct, badge)]
    return {**found[0], **({"next": found[1]} if len(found) > 1 else {})}


def lidl_lu(t):
    plus, web = one(r"Tarif via Lidl Plus : AC: (0,\d\d)€/kWh & DC: (0,\d\d)€/kWh", t), one(r"Tarif via Lidl\.lu ?: AC: (0,\d\d)€/kWh & DC: (0,\d\d)€/kWh", t)
    return grid(*(networks.tier(*band, direct=networks.terms(price(a)), app=networks.terms(price(b))) for band, a, b in zip((("AC", 0, 44), ("DC", 20, 400)), web, plus)))


def continente_pt(t):
    """Supermarkets: the price of the free application, tax included. The price without it comes from the national register."""
    [wait, after] = one(r"taxa de inatividade \((0,\d\d) ?€/min após (\d+) ?mins? de tolerância\)", t)
    if "Os valores apresentados incluem IVA" not in t or not re.search(r"serviço, cobrado em kWh, é reservado a clientes com App Cartão Continente|Entre na App Cartão Continente e aceda ao Continente Plug&Charge", t):
        raise ValueError("Continente: tax or way to pay not found")
    kwh = {name: one(rf"Continente Plug&Charge {name} \[Até {kw} ?kW\] – (0,\d\d) ?€/kWh", t)[0] for name, kw in (("Normal", 22), ("Rápido", 120), ("Ultrarrápido", 350))}
    idle = {"graceMinutes": int(after), "eurPerMinute": fee(wait)}
    return grid(*(networks.tier(*band, app=networks.terms(price(kwh[name]), idle=dict(idle))) for name, *band in (("Normal", "AC", 0, 22.2), ("Rápido", "DC", 0, 120), ("Ultrarrápido", "DC", 120, 350))))


def atlante_pt(t):
    """One price of the free application for every fast charger of the country, tax included. The page announces it before it applies."""
    announced = re.search(r"Novo preço único e transparente – A partir de (\d+) de (\w+) de (\d{4})", t)
    kwh, = one(r"rede rápida e ultra-rápida nacional ?\(50 ?kW ou mais\), dentro e fora da rede Atlante, têm um valor total de (0,\d\d) ?€/kWh ?, já com energia, taxa de utilização e impostos", t)
    made = grid(networks.tier("DC", 49.9, 1000, app=networks.terms(price(kwh))))
    if not announced:
        return made
    months = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
    return {**grid({"all": []}), "next": {"from": f"{announced[3]}-{months.index(announced[2]) + 1:02d}-{int(announced[1]):02d}", **made}}


def q8_lu(t):
    kwh, = one(r"avec votre carte Q8 electric, l[’']appli Q8 et votre carte bancaire, et (\d\d) centimes par kWh \(TVA comprise\) au Luxembourg", t)
    if "Chez nos partenaires (réseau d’itinérance), le prix par borne est toujours indiqué dans l’app Q8. Par session de recharge, des frais de connexion de" not in t:
        raise ValueError("Q8: the connection fee is no longer that of the partners alone")
    return grid(*(networks.tier(*band, direct=networks.terms(price("0." + kwh))) for band in (("AC", 0, 44), ("DC", 20, 1000))))  # "Sur nos 350 bornes": all of them.


def aral_lu(t):
    """Contract without a monthly fee, abroad. The price paid by card at the charger is only printed for Germany."""
    if "An Aral pulse und bp pulse Ladepunkten fallen bei Nutzung der Aral pulse App oder Ladekarte keine Standzeitgebühren an" not in t:
        raise ValueError("idle fee wording changed")
    kwh, = one(r"Klassik & Extra-Tarif – Preise im Ausland \(bp pulse\) Land AC \(22 kW oder weniger\) DC \(50 kW oder weniger\) DC \(mehr als 50 kW\) .{0,200}?Luxemburg - (0,\d\d) €/kWh", t)
    return grid(networks.tier("DC", 20, 1000, app=networks.terms(price(kwh))))


CARDS = {
    "plenitude_it": ("https://eniplenitude.com/mobilita-elettrica/tariffe-ricarica-auto-elettrica", plenitude_it),
    "enel_it": ("https://www.enel.it/it-it/mobilita-elettrica/tariffe-abbonamenti", enel_it),
    "duferco_it": ("https://dufercoenergia.com/dufercomobility/servizi-ricarica/", duferco_it),
    "freetox_it": ("https://freeto-x.it/metodi-di-pagamento/pagamento-con-carta-di-credito/", freetox_it),
    "neogy_it": ("https://www.neogy.it/en/public-network-charging/direct-payment.html", neogy_it),
    "enbw_de": ("https://www.enbw.com/service/faq/e-mobilitaet", enbw_de),
    "migrol_ch": ("https://www.migrol.ch/fr/concernant-la-voiture/bornes-de-recharge/bornes-de-recharge-publiques/", migrol_ch),
    "evpass_ch": ("https://www.evpass.ch/fr_ch/laden/preise.model.json", evpass_ch),
    "fastned_ch": ("https://www.fastnedcharging.com/en/charging/tariffs", fastned_ch),
    "lidl_ch": ("https://www.lidl.ch/c/de-CH/e-ladesaeulen/s10023632", lidl_ch),
    "move_ch": ("https://move.ch/de/private/abos/move-light.php", move_ch),
    "move_comfort_ch": ("https://move.ch/de/private/abos/move-comfort.php", move_ch),
    "ewego_de": ("https://www.ewe-go.de/ladetarif", ewego_de),
    "ewego_adhoc_de": ("https://www.ewe-go.de/faq", ewego_adhoc_de),
    "aldisued_de": ("https://www.e-ladestation.aldi-sued.de/how-to", aldisued_de),
    "ewego_late_de": ("https://www.ewe-go.de/faq/blockiergebuehr", ewego_late_de),
    "berlinerstadtwerke_de": ("https://berlinerstadtwerke.de/faq-beitrag/was-kostet-das-laden-an-den-ladestationen-der-berliner-stadtwerke/", berlinerstadtwerke_de),
    "swbbonn_de": ("https://www.stadtwerke-bonn.de/energie/privatkunden/produkte/e-mobilitaet/oeffentliche-ladestationen", swbbonn_de),
    "nergie_de": ("https://www.n-ergie.de/privatkunden/produkte/elektromobilitaet/unterwegs_laden", nergie_de),
    "rewag_de": ("https://www.rewag.de/e-mobilitaet/ladestrom-tarif", rewag_de),
    "pfalzwerke_de": ("https://www.pfalzwerke.de/privatkunden/emobilitaet/unterwegs-laden", pfalzwerke_de),
    "newenergie_de": ("https://www.new-energie.de/elektromobilitaet/preise-ladekarte", newenergie_de),
    "sachsenenergie_de": ("https://www.sachsenenergie.de/wps/portal/energie/cms/menu_main/privatkunden/elektromobilitaet/zuhause-unterwegs/elektroauto-oeffentlich-laden", sachsenenergie_de),
    "aral_de": ("https://www.aral.de/de/global/retail/pulse/tarife-bezahlmethoden.html", aral_de),
    "deer_de": ("https://www.deer-mobility.de/laden-unterwegs/", deer_de),
    "shell_fr": ("https://www.shell.fr/recharge-electrique/tarifs-de-shell-recharge.model.json", shell_fr),
    "repsol_es": ("https://www.repsol.es/particulares/vehiculos/movilidad-electrica/pago-por-recarga/", repsol_es),
    "osprey_gb": ("https://www.ospreycharging.co.uk/pricing-and-payment", osprey_gb),
    "fastned_fr": ("https://www.fastnedcharging.com/fr/recharge/tarifs", fastned_fr),
    "bppulse_fr": ("https://www.bppulse.com/fr-fr/Tarifs", bppulse_fr),
    "iecharge_fr": ("https://iecharge.io/fr/prix/", iecharge_fr),
    "pluginn_fr": ("https://www.renault.fr/solutions-de-recharge/plug-inn-fast-charge.html", pluginn_fr),
    "ionity_fr": ("https://www.ionity.eu/fr/abonnements", ionity_fr),
    "ionity_abroad_fr": ("https://www.ionity.eu/fr/abonnements", ionity_abroad),
    "izivia_mamp_fr": ("https://izivia.com/installation-bornes-de-recharge/metropole-aix-marseille-provence", izivia_mamp_fr),
    "ubitricity_fr": ("https://ubitricity.com/fr/conducteur/tarifs/", ubitricity_fr),
    "totalenergies_fr": ("https://services.totalenergies.fr/particuliers/energies-vehicules/electrique-rechargeable/pourquoi-choisir-electrique-totalenergies", totalenergies_fr),
    "totalenergies_promo_fr": ("https://chargeplus.totalenergies.com/fr/op-prix-en-baisse-recharge-electrique/", totalenergies_promo_fr),
    "totalenergies_zen_fr": ("https://chargeplus.totalenergies.com/fr/optionzen/", totalenergies_zen_fr),
    **{f"allego_{key}": ("https://www.allego.eu/pricing/?lang=en", allego(country)) for key, country in {"fr": "France", "be": "Belgium", "nl": "Netherlands", "de": "Germany", "it": "Italy", "es": "Spain"}.items()},
    "interparking_be": ("https://www.interparking.be/fr/charging/", interparking_be),
    "totalenergies_nl": ("https://totalenergies.nl/elektrisch-rijden/vind-laadpunt", totalenergies_nl),
    "totalenergies_gb": ("https://totalenergies.co.uk/pricing-update-effective-16-november-2026", totalenergies_gb),
    "pogo_gb": ("https://pogocharge.com/pricing", pogo_gb),
    "electrip_it": ("https://electripglobal.com/driver", electrip_it),
    "iplanet_it": ("https://iplanet.eu/tariffe/", iplanet_it),
    "fastway_it": ("https://www.fastway.energy/guida-alla-ricarica/", fastway_it),
    "acciona_es": ("https://recarga.acciona.com/", acciona_es),
    "chargebrussels_be": ("https://www.charge.brussels/fr_BE/charges-parking", chargebrussels_be),
    "eranovum_es": ("https://eranovum.energy/es/nuestras-tarifas/", eranovum("es")),
    "eranovum_fr": ("https://eranovum.energy/es/nuestras-tarifas/", eranovum("fr")),
    "eze_de": ("https://app.eze.network/", eze_de),
    "entega_de": ("https://www.entega.de/elektromobilitaet/ladekarte/", entega_de),
    "aldinord_de": ("https://www.aldi-nord.de/unternehmen/presse/aldi-antwort/aldi-antwort-preissenkung-ladesaeule.html", aldinord_de),
    "leipzig_de": ("https://www.l.de/stadtwerke/privatkunden/e-mobilitaet/unterwegs-laden/", leipzig_de),
    "contipark_de": ("https://www.contipark.de/de/parken/", contipark_de),
    "antwerp_be": ("https://www.antwerpenlaadt.be/tarieven", antwerp_be),
    "chargy_lu": ("https://www.enodrive.lu/fr/tarifs/", chargy_lu),
    "lidl_lu": ("https://www.lidl.lu/c/bornes-de-recharge/s10023344", lidl_lu),
    "q8_lu": ("https://www.q8.lu/recharge-electrique/q8-electric-tarifs", q8_lu),
    "aral_lu": ("https://www.aral.de/de/global/retail/pulse/tarife-bezahlmethoden.html", aral_lu),
    "continente_pt": ("https://feed.continente.pt/plug-charge", continente_pt),
    "atlante_pt": ("https://atlante.energy/pt-pt/tarifas-de-energia/", atlante_pt),
    **networks.CARDS,
}
SITES = {**networks.SITES, "contipark_de": {slug: f"https://www.contipark.de/de/parken/{slug}/" for slug in CONTIPARK}}


# The page itself holds no text: (script of the page that draws it, or None, how its words are read).
DRAWN = {"aldisued_de": (r'src="(main-[A-Z0-9]+\.js)"', script_text), "newenergie_de": (None, rich_text), "eze_de": (r'src="(/?assets/index-[\w-]+\.js)"', eze_words), **{f"allego_{c}": (None, blocks) for c in ("fr", "be", "nl", "de", "it", "es")},
         **{key: (r'src="(/?assets/index-[0-9a-f]+\.js)"', lambda script: text(networks.quoted(script))) for key in ("mobisdec_fr", "aube_fr")}}

# Documents a page links to, read with its text: a table file by its cells, a station list by its digest only.
LINKED = {"totalenergies_promo_fr": (r'href="(https://chargeplus\.totalenergies\.com/wp-inside/uploads/[^"]+\.pdf)"', sha),
          "shell_fr": (r'"(https://www\.shell\.fr/electric-charging/tarifs-de-shell-recharge/[^"]+/Tarifs-de-Shell-Recharge-France\.xlsx)"', sheet_words),
          **{key: (pattern, sha) for key, pattern in networks.LINKED.items()}}


def site_words(key, read):
    """The pages of the car parks, one after the other. A page taken down is left out; any other failure stops the card."""
    out = []
    for name, url in SITES[key].items():
        try:
            page = read(url, key[-2:]).decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code not in (404, 410):
                raise
            continue
        place = next((x["address"] for block in re.findall(r'(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page) for x in as_list(json.loads(block)) if x.get("@type") == "ParkingFacility" and "address" in x), None)
        out.append(f"[page {name}] " + (f"[place {place['streetAddress']} | {place['postalCode']}] " if place else "") + text(page))
    return " ".join(out)


as_list = lambda value: [x for x in (value if isinstance(value, list) else [value]) if isinstance(x, dict)]


def words_of(key, url, raw, read):
    if key in SITES:
        return site_words(key, read)
    if raw.startswith(b"%PDF-"):
        done = subprocess.run(["pdftotext", "-layout", "-", "-"], input=raw, capture_output=True, timeout=60)
        if done.returncode:
            raise ValueError("unreadable document")
        return re.sub(r"\s+", " ", done.stdout.decode("utf-8")).strip()
    body = raw.decode("utf-8")
    if key in DRAWN:
        script, shape = DRAWN[key]
        if script:
            body = read(urllib.parse.urljoin(url, one(script, body)[0]), key[-2:]).decode("utf-8")
        return re.sub(r"\s+", " ", shape(body)).strip()
    if key.startswith("qwello_"):
        return body  # A list of stations, read as such.
    if key == "reveo_fr":
        return networks.reveo_words(json.loads(body), text)
    page = text(strings(json.loads(body)) if url.endswith(".json") else body)
    if key in LINKED:
        pattern, shape = LINKED[key]
        found = sorted({urllib.parse.urljoin(url, u.replace("\\/", "/")) for u in re.findall(pattern, body)})[:6]
        page = " ".join([page, *(f"[linked document {u.rsplit('/', 1)[-1]} {shape(read(u, key[-2:]))}]" for u in found)])
    return page


LAST = {}  # host: when it was last asked. Several networks share one website, which answers 503 to a burst.
TURN = collections.defaultdict(threading.Lock)  # host: one request at a time, whatever the number of websites read side by side.
FINAL = (401, 403, 404, 410)  # An answer, not a breakdown: asking again would not change it.


CHAINS = {}  # host: how its certificate is verified, when the server forgets to send the whole chain.


def described(pem):
    """(address of the issuer's certificate, whether this one is a root) as written in a certificate."""
    shown = subprocess.run(["openssl", "x509", "-noout", "-subject", "-issuer", "-ext", "authorityInfoAccess"], input=pem, capture_output=True, text=True, timeout=60).stdout
    names = [m[1].strip() for m in (re.search(rf"^{k}=(.+)$", shown, re.M) for k in ("subject", "issuer")) if m]
    where = re.search(r"CA Issuers - URI:(http://\S+)", shown)
    return where and where[1], len(names) < 2 or names[0] == names[1]


def chain(host):
    """The usual full verification, up to a root already trusted here, with the intermediate certificates (three at most) that the server
    leaves out. Browsers do the same: they read each one at the address written in the certificate before it."""
    pem, links = ssl.get_server_certificate((host, 443), timeout=45), []
    while len(links) < 3 and (where := described(pem)[0]):
        with urllib.request.urlopen(urllib.request.Request(where, headers=UA), timeout=45) as stream:
            raw = stream.read(CAP)
        if not raw.startswith((b"-----BEGIN CERT", b"\x30")):  # Another kind of file: the verification will say what is missing.
            break
        pem = raw.decode() if raw.startswith(b"-----BEGIN") else ssl.DER_cert_to_PEM_cert(raw)
        if described(pem)[1]:  # A root is never added: it is already trusted here, or it is not.
            break
        links.append(pem)
    if not links:
        raise ValueError(f"{host}: incomplete certificate chain")
    context = ssl.create_default_context()
    context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN  # The certificates added are links, never roots.
    context.load_verify_locations(cadata="\n".join(links))
    return context


def fetch(url, language, pause=6):
    host = urllib.parse.urlsplit(url).netloc
    pause = 2 if host == "www.contipark.de" else pause  # One page per car park.
    for wait in (3, 45, None):
        try:
            with TURN[host]:
                time.sleep(max(0, min(pause, LAST.get(host, -pause) + pause - time.monotonic())))
                LAST[host] = time.monotonic()
                with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, "Accept-Language": LANGUAGE[language]}), timeout=45, context=CHAINS.get(host)) as stream:
                    raw = stream.read(CAP + 1)
            if len(raw) > CAP:
                raise ValueError("page too large")
            return raw
        except OSError as error:
            if wait is None or getattr(error, "code", None) in FINAL:
                raise
            if getattr(getattr(error, "reason", None), "verify_code", 0) in (20, 21) and host not in CHAINS:
                CHAINS[host] = chain(host)
            time.sleep(wait)


# Pages of an operator whose website is often down: the last wording read there, with its date. Any later reading replaces it.
# "until": last day of such a reading, where the operator changes its prices every quarter.
READINGS = json.loads((Path(__file__).parent / "public_network_readings.json").read_text(encoding="utf-8"))


def collect(out, now, read=fetch, budget=900, clock=time.monotonic):
    """Websites are read side by side, the cards of one website one after the other. Past the budget (seconds) no new card is started:
    what was read is always written, and a card left out keeps its previous reading."""
    cards, failures, pages, begin = {}, {}, {}, clock()

    def card(key):
        url, parse = CARDS[key]
        try:
            if clock() - begin > budget:
                raise ValueError("not started: out of time")
            raw = pages[url] = pages.get(url) or read(url, key[-2:])  # One page can hold several cards.
            body = words_of(key, url, raw, read)
            try:
                cards[key] = {"url": url, "fetchedAt": now(), "pageSha256": sha(raw), "tariff": parse(body)}
            except ValueError as error:  # Show the public wording that no longer matches.
                at = max(next((i for i in map(body.find, ("€/kWh", "l'unité", "kWh")) if i > 0), 0), 0)
                failures[key] = f"{error}"[:420] + f" | {len(body)} characters, first price: {body[max(0, at - 160):at + 700]!r}"
        except (OSError, ValueError, TypeError, LookupError, zipfile.BadZipFile) as error:
            failures[key] = f"{type(error).__name__}: {error}"[:300]
            if key in READINGS and isinstance(error, OSError) and now()[:10] <= READINGS[key].get("until", "9999"):
                kept = READINGS[key]
                cards[key] = {"url": url, "fetchedAt": kept["readAt"], "pageSha256": sha(kept["text"].encode()), "tariff": parse(kept["text"])}

    sites = {}
    for key, (url, _) in CARDS.items():
        sites.setdefault(urllib.parse.urlsplit(url).netloc, []).append(key)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for done in [pool.submit(lambda keys: [card(key) for key in keys], keys) for keys in sites.values()]:
            done.result()
    cards, failures = ({key: found[key] for key in CARDS if key in found} for found in (cards, failures))
    if not set(cards) - set(failures):
        raise SystemExit("no tariff card could be read: " + json.dumps(failures))
    body = (json.dumps({"schemaVersion": 1, "checkedAt": now(), "cards": cards, "failures": failures}, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode()
    digest, folder = sha(body), "objects/" + SOURCE.replace(":", "_") + "/"
    target = out / (folder + digest)
    target.mkdir(parents=True)
    (target / "cards.json").write_bytes(body)
    row = {"source": SOURCE, "status": "ok", "artifact_set_sha256": digest, "artifact": folder + digest + "/cards.json", "sha256": digest,
           "files": [{"path": "cards.json", "bytes": len(body), "sha256": digest}]}
    (out / "manifest.json").write_text(json.dumps({"schema_version": 1, "status": "complete", "created_at": now(), "sources": [row]}, indent=1) + "\n")
    return cards, failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    cards, failures = collect(parser.parse_args().out, now)
    for key, card in cards.items():
        print(key, json.dumps(card["tariff"], ensure_ascii=False)[:6000])
    for key, reason in failures.items():
        print(f"::warning title=Tariff card not read::{key}: {reason}")


if __name__ == "__main__":
    main()
