"""Tariff cards of French public charging networks, read by official_tariff_cards.py.

Every card returns {"zones": {zone: [tier, ...]}, "plans": {who pays: fee}}. A tier covers one current and one
power range: {"kind": "AC"|"DC", "over": kW, "upTo": kW, "prices": {who pays: terms}}. Terms: kwh, startedKwh or
unitWh, perMinute (every connected minute), sessionFee, late (after a number of connected minutes, optionally
between two hours), hours (other energy prices between two hours), idle (after charging), maximum, stay (a price of
the time plugged in, by hours of the day: tiers [from minute, euros or null when not settled, minutes of each started block], flat, cap, extraKwh).
A sentence of the page is a literal template with price slots: another price is read, another sentence fails.
"""
import datetime
from pathlib import Path
import json
import re

ALL = "all"
NUMBER = r"(\d{1,2}(?:,\d{1,3})?)"
squeeze = lambda words: re.sub(r"\s+", "", words).replace("’", "'")


def number(value):
    return round(float(value.replace(",", ".")), 4)


def fill(template, body, times=1):
    """Values of the {} slots of a sentence, spaces and capitals aside. `times`: how many tables of the page share the sentence."""
    pattern = NUMBER.join(re.escape(part) for part in squeeze(template).split("{}"))
    found = list(dict.fromkeys(tuple(map(number, m.groups())) for m in re.finditer(pattern, squeeze(body), re.I)))
    if len(found) != times:
        raise ValueError(f"{len(found)} readings for {template[:60]!r}")
    return found[0] if times == 1 else found


def say(body, *sentences):
    for sentence in sentences:
        if squeeze(sentence).lower() not in squeeze(body).lower():
            raise ValueError(f"wording changed: {sentence[:80]!r}")


def terms(kwh=None, **more):
    """One price. The bounds only catch a misread page."""
    if kwh is not None and not 0.1 <= kwh <= 1:
        raise ValueError(f"energy price out of range: {kwh}")
    if any(not 0 < fee["eurPerMinute"] <= 1 for fee in more.get("late") or []):
        raise ValueError(f"late fee out of range: {more['late']}")
    return {**({"kwh": kwh} if kwh is not None else {}), **{k: v for k, v in more.items() if v is not None}}


def late(minutes, rate, start=None, end=None):
    return {"afterMinutes": minutes, "eurPerMinute": rate, **({"from": start, "to": end} if start else {})}


def tier(kind, over, up_to, **prices):
    return {"kind": kind, "over": over, "upTo": up_to, "prices": prices}


def network(tiers, **plans):
    return {"zones": tiers if isinstance(tiers, dict) else {ALL: tiers}, "plans": plans}


def picture(body, *digests):
    """Prices printed only in a picture or a document: read by a person, recognised by its digest."""
    seen = dict(re.findall(r"\[linked document (\S+) ([0-9a-f]{64})\]", body))
    if not set(digests) <= set(seen.values()):
        raise ValueError("new tariff document to read: " + str(seen))


def mobive_fr(t):
    paid = "{} € TTC/kWh {} € TTC/minute"
    say(t, "départements 16, 17, 19, 23, 24, 33, 40, 47 et 87 Non abonnés", "dans le département 64 Non abonnés", "tout kWh et toute minute entamés sont facturés")

    def tiers(split, evening, waits, caps):
        names = {600: "10h", 180: "3h", 150: "2h30", 90: "1h30", 60: "1h", 30: "30 minutes"}
        body = ""
        for i, scope in enumerate((f"PDC et/ou borne PDC délivrant une puissance AC inférieure ou égale à {split} kVA", f"PDC délivrant une puissance AC strictement supérieure à {split} kVA",
                                   "PDC délivrant une puissance DC comprise entre 22 kVA et 39 kVA", "PDC délivrant une puissance DC comprise entre 40 kVA et 60 kVA",
                                   "PDC délivrant une puissance DC strictement supérieure à 60 kVA")):
            hours = f"☀ Tarif Jour (7h/{evening}h) ☾ Tarif Nuit ({evening}h/7h) {paid} Pas de plus-value de nuit" if i < 2 else f"Tarif unique {paid}"
            body += f"{scope} Prix kWh Plus-value horaire à partir de {names[waits[i]]} de connexion (€/min) {hours}"
        other, member = fill(body, t, 2)
        if any(a < b for a, b in zip(other, member)):
            raise ValueError("Mobive: the first table is no longer the one without subscription")
        who = lambda row, i, cap: terms(row[2 * i], startedKwh=True, late=[late(waits[i], row[2 * i + 1], *(("07:00", f"{evening}:00") if i < 2 else ()))], maximum=cap)
        return [tier(*band, direct=who(other, i, caps[0]), abonnement=who(member, i, caps[1]))
                for i, band in enumerate((("AC", 0, split), ("AC", split, 50), ("DC", 21, 39), ("DC", 39, 60), ("DC", 60, 400)))]
    cap = "Montant maximal de la transaction : {} € TTC par transaction pour les "
    west = fill(cap + "abonnés à Mobive (3). " + cap + "non abonnés à Mobive (itinérants, usagers à l'acte)", t)
    south = fill(cap + "abonnés (3) " + cap + "non abonnés (itinérants, usagers à l'acte)", t)
    return network({"16 17 19 23 24 33 40 47 87": tiers(8, 22, (600, 150, 90, 60, 30), west[::-1]), "64": tiers(7, 23, (600, 180, 60, 60, 30), south[::-1])},
                   abonnement={"annualEur": fill("Je m'abonne pour seulement {}€/an", t)[0]})


def mobisdec_fr(t):
    *steps, stay = fill("Borne lente 7 KVa {} €/kWh Borne normale 22 et 25 KVa {} €/kWh Borne rapide 50 Kva {} €/kWh Borne rapide 100 Kva {} €/kWh Borne rapide 150 Kva et plus {} €/kWh "
                        "Majoration pour immobilisation du service (recharge terminée depuis 15min et véhicule encore branché) {} €/min", t)
    say(t, "le coût de l'immobilisation de minuit à 7h00 ne sera pas appliqué")
    idle = {"graceMinutes": 15, "eurPerMinute": stay, "exempt": ["00:00", "07:00"]}
    # Limits between the classes: those of the network's own payment application, whatever the current.
    limits = (0, 8, 32, 52.5, 122.5, 400)
    return network([tier(kind, a, b, direct=terms(steps[i], idle=idle)) for i, (a, b) in enumerate(zip(limits, limits[1:])) for kind in ("AC", "DC")])


def echarge50_fr(t):
    member = "Tarif valable pour les utilisateurs abonnés Téléchargez l'application "
    other = "Tarif pour les utilisateurs non abonnés Téléchargez l'application "
    row = lambda who: f"Borne Normale AC ≤ 22 kW {{}}€ / kWh {who}Borne Normale DC ≤ 30 kW {{}}€ / kWh {who}Borne Rapide DC > 30 kW {{}}€ / kWh {who}"
    prices = fill(row(member) + row(other), t)
    slow, fast = fill("Bornes Normales (≤ 30 kW) De 8h à 20h : 15 min après la fin de la charge complète, application d'une pénalité de {} €/min . De 20h à 8h : pas de pénalité, afin de favoriser "
                      "la charge de nuit. Bornes Rapides (> 30 kW) 15 min après la fin de la charge complète, application d'une pénalité de {} €/min", t)
    idle = lambda i: {"graceMinutes": 15, "eurPerMinute": fast} if i == 2 else {"graceMinutes": 15, "eurPerMinute": slow, "exempt": ["20:00", "08:00"]}
    return network([tier(*band, direct=terms(prices[3 + i], idle=idle(i)), abonnement=terms(prices[i], idle=idle(i))) for i, band in enumerate((("AC", 0, 22), ("DC", 0, 30), ("DC", 30, 400)))],
                   abonnement={"monthlyEur": fill("Optez pour un abonnement à seulement {} € / mois", t)[0]})


def ouestcharge_fr(t):
    more = "+ {}€ pour les non abonnés - hors frais supplémentaires des opérateurs extérieurs "
    normal, fast, ultra = "Borne normale : {}€ / kWh ", "Borne rapide : {}€ / kWh ", "Borne ultra rapide : {}€ / kWh "
    wait = lambda when, tail="": f"Après la {when} heure de votre session de charge : Majoration tarifaire de +{{}}€/min{tail} "
    day, star, cap = " entre 7h et 21h", "*", "*La majoration tarifaire est plafonnée à {}€ par session de charge "
    window = ("07:00", "21:00")

    def zone(template, plan):
        """plan: per tier, minutes before the fee, its hours, whether the published ceiling applies."""
        values = list(fill(template, t))
        ceiling, out = values.pop() if any(p and p[2] for p in plan) else None, []
        for (kind, over, up_to), rule in zip((("AC", 0, 22.2), ("DC", 40, 51), ("DC", 51, 400)), plan):
            kwh, fees = values.pop(0), None
            if rule:
                fees = [{**late(rule[0], values.pop(0), *(rule[1] or ())), **({"maximumEur": ceiling} if rule[2] else {})}]
            extra = values.pop(0)
            out.append(tier(kind, over, up_to, direct=terms(kwh, late=fees, sessionFee=extra), abonnement=terms(kwh, late=fees)))
        if values:
            raise ValueError("Ouest Charge: values left over")
        return out
    late49 = lambda when: f"Après {when} de votre session de charge entre 7h et 21h : Majoration tarifaire de +{{}}€/min "
    zones = {"49": zone(normal + late49("la 5ème heure") + more + fast + late49("la 1ère heure") + more + ultra + late49("les premières 45 min") + more, ((300, window, False), (60, window, False), (45, window, False))),
             "44": zone("Loire-Atlantique (44) " + normal + wait("4ème", day) + more + fast + wait("1ère", day) + more, ((240, window, False), (60, window, False))),
             "35": zone("Ille-et-Vilaine (35) " + normal + wait("5ème", day + star) + more + fast + wait("1ère", star) + more + ultra + wait("1ère", star) + more + cap,
                        ((300, window, True), (60, None, True), (60, None, True))),
             "29": zone("Finistère (29) " + normal + more + fast + wait("1ère", star) + more + ultra + wait("1ère", star) + more + cap, (None, (60, None, True), (60, None, True))),
             "22": zone("Côtes d'Armor (22) " + normal + wait("5ème", day + star) + more + fast + wait("1ère", star) + more + ultra + wait("1ère") + more + cap,
                        ((300, window, True), (60, None, True), (60, None, False)))}
    # The subscription price is not on this page: only the price without subscription is kept.
    for tiers in zones.values():
        for row in tiers:
            del row["prices"]["abonnement"]
    return network(zones)


def morbihan_fr(t):
    slow, slow_minute, fast, fast_minute, yearly, slow_member, fast_member = fill(
        "Sans abonnement réseau normal {} € / kWh + {} € / min réseau rapide * {} € / kWh + {} € / min Avec abonnement ( {} € / an ) réseau normal {} € / kWh réseau rapide * {} € / kWh", t)
    [hour] = fill("Toute connexion de plus de 8h sur le réseau normal se voit appliquer un montant forfaitaire de {}€ par heure supplémentaire entamée. "
                  "Pour le réseau rapide cela s'applique à partir de 4h de connexion. * borne à partir de 50kW", t)
    stay = lambda after: [{"afterMinutes": after, "eurPerMinute": hour / 60, "stepMinutes": 60}]
    normal = {"direct": terms(slow, perMinute=slow_minute, late=stay(480)), "abonnement": terms(slow_member, late=stay(480))}
    quick = {"direct": terms(fast, perMinute=fast_minute, late=stay(240)), "abonnement": terms(fast_member, late=stay(240))}
    return network([tier("AC", 0, 49, **normal), tier("DC", 0, 49, **normal), tier("AC", 49, 400, **quick), tier("DC", 49, 400, **quick)], abonnement={"annualEur": yearly})


def te80_fr(t):
    slow, minute, night, fast, fast_minute = fill(
        "Pour les bornes de puissance de 3 à 22 kW : {}€/kWh Pour les bornes de 7 kW : pas de temps de connexion facturé Pour les bornes possédant un point de charge de puissance 22kW "
        "(même si la connexion se fait sur la prise 3 kW) : Temps de connexion < à 2h : non facturé Temps de connexion* > à 2h : {}€/minute (par minute entamée) sauf entre 19h et 9h : {} €/minute "
        "(par minute entamée) Bornes rapides (50kW) : {}€/kWh Temps de connexion* > à 1h : {}€/minute", t)
    return network({"station with a 22 kW point": [tier("AC", 0, 22, direct=terms(slow, late=[late(120, minute, "09:00", "19:00"), late(120, night, "19:00", "09:00")]))],
                    "station up to 7 kW": [tier("AC", 0, 7.5, direct=terms(slow))],
                    "fast station": [tier("DC", 49, 50, direct=terms(fast, late=[late(60, fast_minute)]))]})


def rouen_fr(t):
    """Subscribers pay less, but the page does not give the price of the subscription: only the price of all others is kept.
    Car parks below 22 kW add the price of the car park itself and are left out."""
    head = ("Abonnés MOBI recharge Rouen Normandie Itinérants (opérateurs nationaux et européens) Coût de la recharge Coût de connexion Coût de la recharge Coût de connexion Tarif jour (7h - 22h) "
            "Tarif jour (7h - 22h) {}€/kWh %s gratuites puis {}€/min {}€/kWh * * Hors frais d'itinérance de votre opérateur de mobilité. %s gratuites puis {}€/min Tarif nuit (22h - 7h) "
            "Tarif nuit (22h - 7h) {}€/kWh Gratuit {}€/kWh")
    say(t, "Recharge lente – 3,7 kW Recharge normale – 22 kW Recharge rapide – 90 kW")
    out = []
    for kind, over, up_to, wait, minutes in (("AC", 21, 22.2, "2h", 120), ("DC", 89, 91, "30 min", 30)):
        _, _, day, rate, _, night = fill(head % (wait, wait), t)
        if day != night:
            raise ValueError("Rouen: two prices for passing drivers")
        out.append(tier(kind, over, up_to, direct=terms(day, late=[late(minutes, rate, "07:00", "22:00")])))
    return network(out)


def ardenne_fr(t):
    low, high = fill("Tarification avec Freshmile : > Borne 7 kVA : {} € / heure > Borne 22 kVA : {} € / heure", t)
    return network([tier("AC", 0, 7.5, direct=terms(perMinute=low / 60)), tier("AC", 21, 22.2, direct=terms(perMinute=high / 60))])


def aube_fr(t):
    """Sold by started unit of 6 kWh. The subscribers' own price needs a subscription the page does not price."""
    [unit] = fill("Utilisateur occasionnel Lancement de charge via smartphone sans compte {} € l'unité (quelle que soit la borne utilisée)", t)
    say(t, "Une unité permet d'obtenir 6kWh de charge")
    return network([tier(kind, 0, 60, direct=terms(round(unit / 6, 6), unitWh=6000)) for kind in ("AC", "DC")])


def sdehg_fr(t):
    start, kwh, hour = fill("Coût de connexion : {} € Coût de charge : {} € / kWh Coût au-delà de 4 h de connexion : {} € / h", t)
    return network([tier("AC", 0, 22.2, direct=terms(kwh, sessionFee=start, late=[late(240, hour / 60)]))])


def ecocharge77_fr(t):
    picture(t, "4a4105045ee5625a5d3d08ad260a5a3a08b871c637568e3e70372ed065459078")
    say(t, "Ces tarifs ne s'appliquent qu'aux usagers utilisant un badge Ecocharge77, l'application mobile Ecocharge77, la recharge par QR Code ou leur carte bancaire")
    slow, fast = terms(.36, late=[late(180, .036, "08:00", "21:00")]), terms(.46, late=[late(60, .2)])
    return network([tier("AC", 0, 24, direct=slow), tier("DC", 0, 25.5, direct=slow), tier("DC", 49, 400, direct=fast)])


def volti_fr(t):
    """The subscribers' price is left out: neither picture gives the price of the subscription."""
    picture(t, "29b09f870f22d758f6e037ab63a1f35f15902ad8e4e8f09cee64080e1bbf1830", "e823d573417586f0d1bc870420c12a1c56e82768197b6494976b0c7002a5c47e")
    say(t, "BORNES JUSQU'A 22 kW BORNES > 22 kW")
    return network([tier("AC", 0, 22.2, direct=terms(.4, late=[late(180, .25, "07:00", "22:00")])), tier("DC", 22.2, 400, direct=terms(.8, late=[late(60, .25)]))])


def evadea_fr(t):
    picture(t, "268f220aa35c9f492178797c3959c3eb64fbf848f7972b3b5b6fea00f60669d8")
    block = lambda eur: {"graceMinutes": 5, "blockMinutes": 15, "blockEur": eur}
    price = lambda kwh, eur: {"direct": terms(kwh, startedKwh=True, idle=block(eur))}
    return network({"motorway": [tier("AC", 22, 99.9, **price(.48, 6)), tier("DC", 0, 99.9, **price(.48, 6)), tier("DC", 99.9, 400, **price(.62, 6))],
                    "elsewhere": [tier("DC", 0, 29.9, **price(.4, .5)), tier("DC", 29.9, 59.9, **price(.48, 5)), tier("DC", 59.9, 400, **price(.58, 5))]})


def syder_fr(t):
    picture(t, "64c9a11c7cd51b9a97a2e0ee49258bff45582955aab9d39e30dae5db7f0c5c04")
    slow, fast = {"graceMinutes": 30, "eurPerMinute": 4 / 60, "exempt": ["22:00", "07:00"]}, {"graceMinutes": 60, "blockMinutes": 60, "blockEur": 4}
    return network([tier(kind, a, b, direct=terms(other, idle=idle), carte=terms(own, idle=idle))
                    for kind, a, b, own, other, idle in (("AC", 0, 50, .25, .35, slow), ("DC", 0, 50, .25, .35, slow), ("DC", 50, 400, .4, .5, fast))], carte={"monthlyEur": 0})


def sey_fr(t):
    """Same grid as the committee's decision of 20 January 2026 (minutes published by the SEY)."""
    say(t, "sans coût d'abonnement à partir du 01 mars 2026")
    picture(t, *SEY)
    hour = lambda eur: eur / 60
    return network([tier("AC", 21, 22.2, direct=terms(.36, late=[late(120, hour(4), "08:00", "20:00"), late(120, hour(.3), "20:00", "08:00")]), bank=terms(.36, late=[late(120, hour(4))])),
                    tier("DC", 29, 37, direct=terms(.46, late=[late(0, hour(4), "08:00", "20:00"), late(0, hour(1), "20:00", "08:00")]), bank=terms(.46, late=[late(0, hour(4))]))])


def soregies_fr(t):
    """Off-peak 12:00-17:00 and 22:00-07:00. 0.99 EUR per session in every column."""
    picture(t, SOREGIES)
    hours = lambda low, high: [{"from": "12:00", "to": "17:00", "kwh": low}, {"from": "17:00", "to": "22:00", "kwh": high}, {"from": "22:00", "to": "07:00", "kwh": low}, {"from": "07:00", "to": "12:00", "kwh": high}]
    rows = ((0, 22.2, late(420, .01), (.36, .41), (.27, .38), (.22, .31)), (22.2, 50, late(120, .16), (.42, .47), (.33, .44), (.26, .36)), (50, 200, late(60, .3), (.67, .71), (.42, .59), (.34, .47)))
    who = lambda pair, fee: {"hours": hours(*pair), "sessionFee": .99, "late": [fee]}
    return network([tier(kind, a, b, direct=who(cb, fee), mobilites=who(card, fee), plus=who(plus, fee)) for a, b, fee, cb, card, plus in rows for kind in ("AC", "DC")],
                   mobilites={"monthlyEur": 0}, plus={"monthlyEur": 4.99})


def sigeif_fr(t):
    """The grid itself is a picture: the page dates it, and a new date means new prices to read."""
    say(t, "Grille tarifaire en vigueur (applicable depuis le 1er octobre 2024)", "ne nécessite ni abonnement ni carte spécifique")
    slow = {**late(180, .05), "nightCap": {"from": "20:00", "to": "08:00", "eur": 4}}
    return network([tier("AC", 0, 22.2, direct=terms(.39, late=[slow])), tier("DC", 0, 24, direct=terms(.45, late=[late(120, .2)])), tier("DC", 24, 100, direct=terms(.49, late=[late(60, .3)]))])


def reveo_fr(t):
    """One table per department, in the network's own public data. Prices: subscriber, then everyone else."""
    parts = dict(re.findall(r"\[tariff ([a-z-]+)\](.*?)(?=\[tariff |$)", t))
    regions = dict(re.findall(r"\[region (\w+) ([a-z-]+)\]", t))
    wanted = {"65": "tarifs-bes", "09": "tarifs-bes", "11": "tarifs-bes", "48": "tarifs-bes", "46": "tariff-lot", "66": "tarifs-po", "12": "tariff-aveyron", "34": "tarrif-herault"}
    if {k: regions.get(k) for k in wanted} != wanted:
        raise ValueError(f"Révéo tariffs moved between departments: {regions}")
    two = "{}€ {}€ "
    kwh, minute, day = "Coût au kWh " + two, "Coût à la minute Au-delà de %s de connexion " + two, "Coût à la minute de jour Au-delà de %s de connexion entre 7h%s22h " + two
    long_stay = "Coût à la minute Au-delà de 10h de connexion " + two

    def rows(values, *plan):
        """plan: (kind, over, up to, minutes, hours or None)."""
        out = []
        for i, (kind, over, up_to, wait, window) in enumerate(plan):
            own, other, own_late, other_late = values[4 * i:4 * i + 4]
            waits = wait if isinstance(wait, tuple) else (wait, wait)
            out.append((kind, over, up_to, *(terms(k, late=[late(w, m, *(window or ()))]) for k, m, w in ((own, own_late, waits[0]), (other, other_late, waits[1])))))
        return out
    tiers = lambda found, cap=None: [tier(k, a, b, direct={**other, **({"maximum": cap} if cap else {})}, abonnement={**own, **({"maximum": cap} if cap else {})}) for k, a, b, own, other in found]
    top, night = "Montant maximal de la transaction : {},00 € TTC", "Coût à la minute de nuit Entre 23 h et 7 h 0€ 0€ "
    evening, daytime = ("07:00", "23:00"), ("07:00", "22:00")
    fast, ultra = "Station Rapide (jusqu'à 50kW) ", "Station Haute Puissance (connecteur proposant une puissance supérieure à 50kW) "

    b = parts["tarifs-bes"]
    values = fill("Station Lente (jusqu'à 7kW AC) " + kwh + minute % "10 h" + "Station Normale (jusqu'à 22kW AC) " + kwh + "Coût à la minute de jour Au-delà de 2 h de connexion " + two + night
                  + fast + kwh + minute % "1 h" + ultra + kwh + minute % "30 min", b)
    # Their payment application prices each socket by its own power, a normal socket on a fast station included.
    bes = rows(values, ("AC", 0, 7.5, 600, None), ("AC", 7.5, 22.5, 120, evening), ("DC", 0, 50.5, 60, None), ("DC", 50.5, 400, 30, None))
    bes = tiers([*bes, ("AC", 22.5, 50.5, *bes[2][3:])], fill(top, b)[0])

    p = parts["tarifs-po"]
    values = fill("Station Lente (jusqu'à 7kW AC) Coût au kWhx " + two + minute % "10 h" + "STATION ACCÉLÉRÉE/NORMALE (jusqu'à 22kW AC) " + kwh + "Coût à la minute de jour1 Entre 7h et 23h " + two + night
                  + "STATION INTERMEDIAIRE (24kW DC) " + kwh + "Coût à la minute Au delà de 1h30 de connexion " + two + fast + kwh + minute % "1 h" + ultra + kwh + minute % "30 min", p)
    say(p, "1 Appliqué au-delà de 2 heures de connexion")
    po = tiers(rows(values, ("AC", 0, 7.5, 600, None), ("AC", 7.5, 22.5, 120, evening), ("DC", 21, 30, 90, None), ("DC", 30, 50.5, 60, None), ("DC", 50.5, 400, 30, None)))

    h = parts["tarrif-herault"]
    rest = "Coût à la minute de nuit Entre 22h et 7h 0 € 0 € "
    values = fill("Station Normale (jusqu'à 22kW AC) " + kwh + day % ("3h", "-") + rest + "Station Normale « longue utilisation » (jusqu'à 22kW AC) " + kwh + "Coût à la minute Au dela de 10h de connexion " + two
                  + "Station DC 24KW " + kwh + day % ("1h30", "-") + rest + fast + kwh + "Coût à la minute de jour Au-delà de 1h de connexion " + two + ultra + kwh
                  + "Coût à la minute de jour Au-delà de 30min de connexion " + two, h)
    if values[:4] != values[4:8]:
        raise ValueError("Hérault: long-stay stations have their own price")
    herault = tiers(rows(values[4:], ("AC", 0, 22.2, 180, daytime), ("DC", 22, 26, 90, daytime), ("DC", 26, 50.5, 60, None), ("DC", 50.5, 400, 30, None)))

    l = parts["tariff-lot"]
    row = lambda name, wait: name + kwh + day % (wait, " et ")
    values = fill("Stations normales « longue utilisation » (jusqu'à 22kW) " + kwh + long_stay + row("Stations normales (jusqu'à 22kW) ", "3h") + row("Stations 24kW – Connecteur AC ", "3h")
                  + row("Stations 24kW – Connecteur DC ", "1h30") + row("Stations rapides (jusqu'à 50kW) – Connecteur AC ", "3h") + row("Stations rapides (jusqu'à 50kW) – Connecteur DC ", "1h")
                  + row("Stations ultra-rapides (au-delà de 50kW) – Connecteur AC ", "3h") + row("Stations ultra-rapides (au-delà de 50kW) – Connecteur DC ", "30 min"), l)
    if not values[:4] == values[4:8] == values[8:12] == values[16:20]:
        raise ValueError("Lot: alternating current has several prices")
    # Alternating current on an ultra-fast station is dearer: that station cannot be told from the socket alone.
    lot = tiers(rows((*values[4:8], *values[12:16], *values[20:24], *values[28:32]), ("AC", 0, 50, 180, daytime), ("DC", 21, 30, 90, daytime), ("DC", 30, 50.5, 60, daytime), ("DC", 50.5, 400, 30, daytime)))

    a = parts["tariff-aveyron"]
    split = "Coût à la minute Entre 7 h et 22 h {}€ Au-delà de 3 h de connexion {}€ Au-delà de 2 h de connexion "
    values = fill("Stations normales « longue utilisation »* (jusqu'à 22kW) " + kwh + "Coût à la minute Au-delà de 10 h de connexion " + two + "Station Normale (jusqu'à 22kW AC) " + kwh + split
                  + "Stations 24 kW – Stations rapides – Stations ultra-rapide – AC " + kwh + split + "Stations 24kW – DC " + kwh + minute % "1h30 min" + "Stations rapides (jusqu'à 50kW) – DC " + kwh + minute % "1 h"
                  + "Stations ultra-rapides (au-delà de 50kW) – DC " + kwh + minute % "30 min", a)
    if not values[:4] == values[4:8] == values[8:12]:
        raise ValueError("Aveyron: alternating current has several prices")
    aveyron = tiers(rows((*values[4:8], *values[12:]), ("AC", 0, 50, (180, 120), daytime), ("DC", 22, 26, 90, None), ("DC", 26, 50.5, 60, None), ("DC", 50.5, 400, 30, None)), fill(top, a)[0])
    return network({"09 11 48 65": bes, "66": po, "34": herault, "46": lot, "12": aveyron}, abonnement={"monthlyEur": 1.5})


def tarnais_fr(t):
    normal, minute, night, free, fast, fast_night, fast_minute, top, top_night, top_minute = fill(
        "STATION NORMALE (jusqu'à 22kW) Coût au kWh de jour Entre 7h et 21h {} €/kWh Coût à la minute de jour¹ Entre 7h et 21h Au-delà de 4h de connexion {}€/min Coût au kWh de nuit Entre 21h et 7h {}€/kWh "
        "Coût à la minute de nuit¹ Entre 21h et 7h {}€/min STATION RAPIDE (jusqu'à 50kW) Coût au kWh de jour Entre 7h et 21h {}€/kWh Coût au kWh de nuit Entre 21h et 7h {}€/kWh Coût à la minute Au-delà de 1h de connexion {}€/min "
        "STATION HAUTE PUISSANCE (au-delà de 50 kW) Coût au kWh de jour Entre 7h et 21h {}€/kWh Coût au kWh de nuit Entre 21h et 7h {}€/kWh Coût à la minute Au-delà de 45 min de connexion {}€/min", t.replace("KWh", "kWh"))
    if free:
        raise ValueError("Tarn: a night fee")
    hours = lambda day, dark: [{"from": "07:00", "to": "21:00", **terms(day)}, {"from": "21:00", "to": "07:00", **terms(dark)}]
    quick = terms(hours=hours(fast, fast_night), late=[late(60, fast_minute)])
    # Alternating current declared between 22 and 43 kW is the power of the whole station: neither class is proven.
    return network([tier("AC", 0, 22.2, direct=terms(hours=hours(normal, night), late=[late(240, minute, "07:00", "21:00")])), tier("AC", 42, 44, direct=quick), tier("DC", 22.2, 50.5, direct=quick),
                    tier("DC", 50.5, 400, direct=terms(hours=hours(top, top_night), late=[late(45, top_minute)]))])


def aqui_fr(t):
    member, other, m_late, o_late, f_member, f_other, fm_late, fo_late = fill(
        "STATION NORMALE (JUSQU'À 22 kW AC) Coût au kWh {}€/kWh {}€/kWh Coût à la minute Entre 7h et 22h +{}€/min Au-delà de 3h de connexion +{}€/min Au-delà de 2h de connexion STATION RAPIDE (JUSQU'À 180 kW DC) "
        "Coût au kWh {}€/kWh {}€/kWh Coût à la minute +{}€/min Au-delà de 45min de connexion +{}€/min Au-delà de 45min de connexion", t)
    say(t, "Avec l'offre préférentielle en € TTC Tarifs public en € TTC")
    day = ("07:00", "22:00")
    return network([tier("AC", 0, 22.2, direct=terms(other, late=[late(120, o_late, *day)]), abonnement=terms(member, late=[late(180, m_late, *day)])),
                    tier("DC", 0, 180, direct=terms(f_other, late=[late(45, fo_late)]), abonnement=terms(f_member, late=[late(45, fm_late)]))],
                   abonnement={"monthlyEur": fill("Pour {}€ TTC par mois , l'abonnement AQUÍ vous permet de bénéficier de tarifs préférentiels", t)[0]})


def te53_fr(t):
    """Registered drivers pay no fee per charge, but the page does not say what registering costs: left out."""
    _, n_fee, normal, _, f_fee, fast, _, s_fee, top = fill("Type de bornes Tarif inscrits (abonné) Tarif non-inscrits (TTC) STATION NORMALE (jusqu'à 22 kW) {} €/kWh {} € + {} €/kWh TTC STATION RAPIDE (jusqu'à 50 kW) "
                                                           "{} €/kWh {} € + {} €/kWh TTC SUPER CHARGEURS (180 kW) {} €/kWh {} € + {} €/kWh TTC", t)
    return network([tier("AC", 0, 22.2, direct=terms(normal, sessionFee=n_fee)), tier("DC", 0, 50, direct=terms(fast, sessionFee=f_fee)), tier("DC", 179, 181, direct=terms(top, sessionFee=s_fee))])


def regard_fr(t):
    row = lambda name, when: f"{name} {{}}€/kWh {{}}€/kWh + {{}}€/min {when[0]} + {{}}€/min {when[1]} "
    twice = lambda words: (words, words)
    values = fill("Abonnés Non abonnés " + row("Borne longue durée Limitée a 6h", twice("au delà de 6h de connexion")) + row("Borne longue durée Limitée a 10h", twice("au delà de 10h de connexion"))
                  + row("Borne normale", ("entre 7h et 22h et au delà de 3h de connexion", "entre 7h et 22h et au delà de 2h de connexion")) + row("Borne rapide jusqu'à 50kW", twice("au delà de 1h de connexion"))
                  + row("Borne rapide > 50kW", twice("au delà de 45mins de connexion")), t)
    price = lambda i, who, wait, *day: terms(values[4 * i + who], late=[late(wait, values[4 * i + 2 + who], *day)])
    # The long-stay stations are slow ones that nothing names: slow points carry no price.
    return network([tier("AC", 15, 22.2, direct=price(2, 1, 120, "07:00", "22:00"), abonnement=price(2, 0, 180, "07:00", "22:00")),
                    *(tier(kind, a, b, direct=price(i, 1, wait), abonnement=price(i, 0, wait)) for kind, a, b, i, wait in (("AC", 42, 50, 3, 60), ("DC", 0, 50, 3, 60), ("DC", 50, 400, 4, 45)))],
                   abonnement={"monthlyEur": fill("Abonnement {}€/mois Profitez de réductions", t)[0]})


def modulo_fr(t):
    """The price after a free registration. Without it the page gives the energy but not the late fee."""
    ac, ac_late, _, dc, dc_late, _, fast, fast_late, _ = fill(
        "Points de charge jusqu'à 25kW en courant alternatif (Type 2, prise EF)* {}€ / kWh + {}€ / minute au-delà de 4h de session ({}€/h) Points de charge jusqu'à 25kW en courant continu (CCS, Chademo)* {}€ / kWh "
        "+ {}€ / minute au-delà de 2h de session ({}€/h) Points de charge entre 26kW et 200kW en courant continu (CCS, Chademo)* {}€ / kWh + {}€ / minute au-delà de 1h de session ({}€/h)", t)
    say(t, "Les abonnés MODULO ne paient pas les €/min de dépassement de session la nuit entre 20h et 8h sur les points de charges jusqu'à 25kW", "Inscription gratuite, sans frais mensuels à ce jour",
        "certains territoires ont un tarif de nuit : c'est le cas dans la Marne, avec le tarif jour/nuit, ainsi qu'à Épinal et Gérardmer, avec les heures creuses")
    return network([tier("AC", 0, 25, direct=terms(ac, late=[late(240, ac_late, "08:00", "20:00")])), tier("DC", 0, 25, direct=terms(dc, late=[late(120, dc_late, "08:00", "20:00")])),
                    tier("DC", 26, 200, direct=terms(fast, late=[late(60, fast_late)]))])


def alterbase_fr(t):
    t = re.sub(r"(\d)\.(\d)", r"\1,\2", t)
    grid = "en mode de recharge AC < 24 kW : {}€ TTC/kWh%s en mode de recharge DC < 24 kW : {}€ TTC/kWh%s en mode de recharge DC > 25 kW : {}€ TTC/kWh%s "
    member = fill("Sur les bornes du réseau AlterBase, le coût de la recharge : " + grid % ("", "", ""), t)
    *other, fee = fill("Le coût de la recharge : " + grid % ("*", "*", "*") + "Pour chaque session de recharge, {} € TTC* sera facturé en plus du montant de la recharge", t)
    return network([tier(*band, direct=terms(other[i], sessionFee=fee), abonnement=terms(member[i])) for i, band in enumerate((("AC", 0, 23.9), ("DC", 0, 23.9), ("DC", 25, 400)))],
                   abonnement={"annualEur": fill("Le montant de l'abonnement est de {}€ TTC par an", t)[0]})


def te61_fr(t):
    minute, normal, fast_minute, fast = fill("Borne accélérée (22 kVA) Borne rapide (50 kVA) et borne très haute puissance (160 kVA) {}€ la minute et {}€ du kWh {}€ la minute et {}€ du kWh", t)
    quick = terms(fast, perMinute=fast_minute)
    return network([tier("AC", 0, 22.2, direct=terms(normal, perMinute=minute)), tier("AC", 42, 50, direct=quick), tier("DC", 21, 160, direct=quick)])


def larecharge_fr(t):
    row = "Facturé à la minute De 7h00 à 22h00 {} € TTC/heure De 22h00 à 7h00 {} € TTC/heure "
    *hourly, cap = fill("Bornes lentes (jusqu'à 3 kW) " + row + "Bornes normales (jusqu'à 7 kW) " + row + "Bornes accélérées (jusqu'à 22 kW) " + row
                        + "Tarif au temps de branchement indépendant de l'énergie effectivement délivrée. Plafond de transaction : {} € TTC ATTENTION : le tarif est identique quelle que soit la prise utilisée ou la puissance réelle de recharge", t)
    yearly, less = fill("Abonnement annuel {}€ TTC par an Bénéficiez de {} % de remise sur les tarifs affichés sur les bornes", t)
    stay = lambda i, rate: terms(late=[late(0, hourly[2 * i] * rate / 60, "07:00", "22:00"), late(0, hourly[2 * i + 1] * rate / 60, "22:00", "07:00")], maximum=cap)
    # A socket declared at 3,7 kW is between two classes.
    return network([tier("AC", a, b, direct=stay(i, 1), abonnement=stay(i, 1 - less / 100)) for i, (a, b) in enumerate(((0, 3.2), (3.8, 7.5), (10.9, 22.2)))], abonnement={"annualEur": yearly})


def grandlyon_fr(t):
    """Up to 24 kW: the time plugged in by day, one price by night with 20 kWh inside."""
    row = lambda name: name + (" {}€ /kWh +{}€/min après 45 min" * 3) + " "
    # The day and the night tables give the same prices.
    values = fill(row("Stations jusqu'à 50 kW") + row("Stations 100 kW et plus"), t)
    who = lambda i: {name: terms(values[i + 2 * j], late=[late(45, values[i + 2 * j + 1])]) for j, name in enumerate(("direct", "standard", "frequence"))}
    monthly = lambda name: {"monthlyEur": fill(f"Abonnement {name} Abonnement à {{}}€ TTC / mois", t)[0]}
    # Billed by the minute.
    night = lambda top: f"Stations jusqu'à {top} kW" + " {}€ + {}€/kWh après 20 kWh" * 3 + " "
    by_day = fill("Stations jusqu'à 7 kW {}€ /h {}€ /h {}€ /h Stations jusqu'à 24 kW {}€ /h {}€ /h {}€ /h Stations jusqu'à 50 kW", t)
    dark = fill("Tarifs de Nuit (20h00 - 8h00) Type de Station Tarifs visiteurs sans abonnement Tarifs avec le Pass IZIVIA Standard détails dans l'onglet Pass Grand Lyon Tarifs avec le Pass IZIVIA Fréquence "
                "détails dans l'onglet Pass Grand Lyon " + night(7) + night(24), t)
    slow = lambda i: {name: terms(stay=[{"from": "08:00", "to": "20:00", "tiers": [[0, hourly(by_day[i + j]), 1]]},
                                        {"from": "20:00", "to": "08:00", "flat": dark[2 * (i + j)], "extraKwh": {"over": 20, "eurPerKwh": dark[2 * (i + j) + 1]}}]) for j, name in enumerate(("direct", "standard", "frequence"))}
    # A normal socket declared at 7,4 kW is of the first class, as the intermediaries bill it.
    return network([tier("AC", 0, 7.5, **slow(0)), tier("AC", 7.5, 24.1, **slow(3)), tier("DC", 7.5, 24.1, **slow(3)), tier("AC", 42, 50, **who(0)), tier("DC", 30, 50, **who(0)), tier("DC", 99, 400, **who(6))], standard=monthly("Standard"), frequence=monthly("Fréquence"))


def qwello(country, prefixes):
    """The operator's public price view: one tariff per station, for exact points."""
    def read(body):
        found = {}
        number = lambda money: round(money["significand"] * 10 ** money["power"], 4)
        clock = lambda minutes: f"{minutes // 60:02d}:{minutes % 60:02d}"
        for station in json.loads(body):
            if station["country"] != country:
                continue
            tariff = station["tariff"]
            parts = tariff["chunks"]
            hours, energy, minute = [(c["time"]["start"], c["time"]["end"]) for c in parts], {number(c["costPerKwh"]) for c in parts}, {number(c["costPerMinute"]) for c in parts}
            capped = [c for c in parts if "maxCostTime" in c]
            if (station["currency"] != "EUR" or tariff["version"] != "V2" or tariff["gracePeriodMinutes"] != 0 or len(energy) != 1 or len(minute) != 1 or len(capped) > 1
                    or any(set(c) - {"title", "costPerMinute", "costPerKwh", "time", "maxCostTime"} for c in parts)
                    or not (len(parts) == 1 and hours[0][0] == hours[0][1] and not capped or len(parts) == 2 and hours[0] == hours[1][::-1] and hours[0][0] != hours[0][1])):
                raise ValueError(f"Qwello: tariff not understood: {json.dumps(tariff)[:300]}")
            [per_minute], own = minute, terms(min(energy))
            if per_minute and capped:
                start, end = capped[0]["time"]["start"], capped[0]["time"]["end"]
                if start <= end:
                    raise ValueError("Qwello: the capped hours are not a night")
                own["late"] = [{"afterMinutes": 0, "eurPerMinute": per_minute, "nightCap": {"eur": number(capped[0]["maxCostTime"]), "from": clock(start), "to": clock(end)}}]
            elif per_minute:
                own["perMinute"] = per_minute
            if not .05 <= own["kwh"] <= 1.5 or not 0 <= per_minute <= .5 or not station["id"] or any(not re.fullmatch(prefixes + r"[A-Z0-9]{4,20}", code) for code in station["id"]):
                raise ValueError(f"Qwello: price or point code out of range: {own} {station['id'][:3]}")
            found.setdefault(json.dumps(own, sort_keys=True), set()).update(station["id"])
        codes = [c for group in found.values() for c in group]
        if not codes or len(codes) != len(set(codes)):
            raise ValueError("Qwello: a point with two tariffs, or no point")
        return {"points": [{"prices": {"direct": json.loads(own)}, "evses": sorted(group)} for own, group in sorted(found.items())], "plans": {}}
    return read


dots = lambda t: re.sub(r"(\d)\.(\d)", r"\1,\2", t)
hourly = lambda rate: round(rate / 60, 6)


def lidl_fr(t):
    """Bank card or QR code at the charger. The price of the application is kept apart."""
    grid = "Sur une borne de type AC : {}€ par kW/h* Sur une borne de type DC : {}€ par kW/h*"
    ac, dc = fill("Terminaux de paiement par carte bancaire, carte de mobilité*, QR code : " + grid, t)
    return network([tier("AC", 0, 44, direct=terms(ac)), tier("DC", 20, 400, direct=terms(dc))])


def ilewatt_fr(t):
    grid = "AC Jusqu'à 22kW Jour (8h - 23h) {}€ / kWh + frais d'inactivité {}€ / min* Nuit (23h - 8h) {}€ / kWh DC Jusqu'à 50kW {}€ / kWh + frais d'inactivité {}€ / min* DC Jusqu'à 200kW {}€ / kWh + frais d'inactivité {}€ / min* "
    say(t, "Les frais d'inactivité s'appliquent dès que le véhicule est complètement chargé et tant qu'il reste branché")

    def who(day, stay, night, slow, slow_stay, fast, fast_stay):
        idle = {"graceMinutes": 0, "eurPerMinute": stay, "exempt": ["23:00", "08:00"]}
        energy = {"kwh": day} if day == night else {"hours": [{"from": "08:00", "to": "23:00", "kwh": day}, {"from": "23:00", "to": "08:00", "kwh": night}]}
        return terms(**energy, idle=idle), terms(slow, idle={"graceMinutes": 0, "eurPerMinute": slow_stay}), terms(fast, idle={"graceMinutes": 0, "eurPerMinute": fast_stay})
    monthly, *member = fill("Abonnés : {}€/mois " + grid, t)
    other, member = who(*fill("Visiteurs " + grid, t)), who(*member)
    return network([tier(*band, direct=other[i], abonnement=member[i]) for i, band in enumerate((("AC", 0, 22.2), ("DC", 20, 50), ("DC", 50, 200)))], abonnement={"monthlyEur": monthly})


def saemes_fr(t):
    session, kwh = fill("Un QR Code présent sur chaque borne vous permet de payer sur un site internet dédié. Dans ce cas, les tarifs comprennent un coût de service à {}€ TTC et un coût de recharge de {}€ TTC par KWH", dots(t))
    return network([tier("AC", 0, 22.2, direct=terms(kwh, sessionFee=session))])


def easycharge_fr(t):
    """The fee of the normal chargers is counted by started quarter within hours: the price is given without it."""
    roaming = "Tarif opérateur de mobilité Selon le tarif fixé par l'opérateur de votre abonnement "
    say(t, "Tout kWh et tout quart d'heure de post-charge entamés sont facturés", "* Le tarif post-charge ne s'applique pas la nuit de 22h à 8h pour les bornes de recharge normale")
    energy, block = "Prix de la recharge {} € TTC / kWh ", "Forfait post-charge {} € TTC / 15min au bout de %s de branchement%s "
    usual = fill("Tarifs Gap (05) Tarifs Grand-Chalon (71) Recharge normale jusqu'à 25 kW " + energy + block % ("4h", "*") + roaming + "Recharge rapide à partir de 50 kW et au-delà** " + energy + block % ("2h", ""), t)
    gap = fill("Tarifs spécifiques Gap (05) Recharge normale jusqu'à 25 kW " + energy + roaming + "Recharge rapide entre 50 kW et 100 kW* " + energy
               + "Forfait post-charge {} € TTC / min au bout de 120min de branchement (applicable entre 8h et 20h) " + roaming + "Recharge ultra rapide 120 kW et plus* " + energy
               + "Forfait post-charge {} € TTC / min au bout de 60min de branchement (applicable 24h/24)", t)
    chalon = fill("Tarifs spécifiques Grand-Chalon (71) Recharge normale jusqu'à 25 kW " + energy + block % ("4h", "**") + roaming + "Recharge rapide entre 50 kW et au-delà* " + energy + block % ("2h", ""), t)

    def zone(normal, _, fast, quarter):
        quick = terms(fast, startedKwh=True, late=[{**late(120, round(quarter / 15, 6)), "stepMinutes": 15}])
        return {"normal station": [tier("AC", 0, 25, direct=terms(normal, startedKwh=True, afterUnknown=True)), tier("DC", 0, 25, direct=terms(normal, startedKwh=True, afterUnknown=True))],
                "fast station": [tier("AC", 0, 50, direct=quick), tier("DC", 49, 400, direct=quick)]}
    out = {f"{name}, {kind}": tiers for name, values in (("usual", usual), ("71", chalon)) for kind, tiers in zone(*values).items()}
    mid, high = terms(gap[1], startedKwh=True, late=[late(120, gap[2], "08:00", "20:00")]), terms(gap[3], startedKwh=True, late=[late(60, gap[4])])
    out["05, normal station"] = [tier(kind, 0, 25, direct=terms(gap[0], startedKwh=True)) for kind in ("AC", "DC")]
    return network({**out, "05, fast station": [tier("DC", 49, 100, direct=mid), tier("DC", 119, 400, direct=high)]})


def sydev_fr(t):
    normal, *fast, ultra_start, ultra = fill("Sans abonnement à un opérateur : Borne de recharge normale : {} euro TTC / kWh Borne de recharge rapide : {} euros TTC par acte de charge + {} euro TTC / kWh "
                                             "Super-chargeur : {} euros TTC par acte de charge + {} euro TTC / kWh", t)
    quick = terms(fast[1], sessionFee=fast[0])
    return network([tier("AC", 0, 22.2, direct=terms(normal)), tier("AC", 42, 51, direct=quick), tier("DC", 49, 51, direct=quick), tier("DC", 140, 400, direct=terms(ultra, sessionFee=ultra_start))])


def metropolis_fr(t):
    slow, slow_stay, normal, stay, express, express_stay, town_day, town_night, beside = fill(
        "Tarification post charge Après 10min sans charge 3,7kW {}€/kWh {}€/min¹² 3,7 à 22–25kW {}€/kWh {}€/min¹²³ 180kW (Express) {}€/kWh {}€/min ¹ {} € / min sur la commune de Neuilly-sur-Seine en journée de 8h à 20h "
        "² {} € / min sur la commune de Neuilly-sur-Seine la nuit de 20h à 8h ³ {} € / min sur les bornes 22 kW situées sur les stations ultra-rapides Express", dots(t))
    # The subscriber's price is drawn apart from the grid, not on every reading.
    offer = [[float(v.replace(",", ".")) for v in found] for found in set(re.findall(r"Recharges Express < 180 kW à (\d[.,]\d\d) € TTC / kWh \(au lieu de (\d[.,]\d\d) €\)", t))]
    if len(offer) > 1 or offer and offer[0][1] != express:
        raise ValueError("Métropolis: two prices for the fast stations")
    member = {"abonnement": terms(offer[0][0], idle={"graceMinutes": 10, "eurPerMinute": express_stay})} if offer else {}
    idle = lambda rate: {"graceMinutes": 10, "eurPerMinute": rate}
    base = lambda a, b: [tier("AC", 0, 3.7, direct=terms(slow, idle=idle(a))), tier("AC", 3.7, 22.2, direct=terms(normal, idle=idle(b))), tier("DC", 20, 25.5, direct=terms(normal, idle=idle(b)))]
    # In Neuilly the fee after charging changes with the hour, after a grace the engine counts at one rate only.
    away = {"kwh": normal, "afterUnknown": True}
    return network({"all": base(slow_stay, stay),
                    "Express": [tier("AC", 3.7, 22.2, direct=terms(normal, idle=idle(beside))), tier("DC", 99, 180, direct=terms(express, idle=idle(express_stay)), **member)],
                    "Neuilly": [tier("AC", 0, 3.7, direct=terms(slow, afterUnknown=True)), tier("AC", 3.7, 22.2, direct=terms(**away)), tier("DC", 20, 25.5, direct=terms(**away))]},
                   **({"abonnement": {"monthlyEur": fill("Tarif € TTC Tarifs publics 10 € par an {} € par mois Facturation de la recharge", dots(t))[0]}} if offer else {}))


def labornebleue_fr(t, today=None):
    """The page prints this year's grid and the next one: the day of the reading decides."""
    today = today or datetime.date.today().isoformat()
    if today >= "2027-01-01":
        a, a_stay, b, b_stay, c, c_stay = fill("À partir du 1er janvier 2027 Tarifs TTC Puissance de la borne Tarif de la recharge Tarif du branchement Avantage abonnés Jusqu'à 22 kVA {} € TTC/kWh 60 minutes gratuites puis {} €/minute "
                                               "Plafond de facturation à 12 € de 20h à 8h De 23 kVA à 49 kVA {} € TTC/kWh 60 minutes gratuites puis {} €/minute À partir de 50 kVA {} € TTC/kWh 30 minutes gratuites puis {} €/minute", t)
        slow, mid, fast = (terms(x, late=[late(m, y)]) for x, y, m in ((a, a_stay, 60), (b, b_stay, 60), (c, c_stay, 30)))
        return network([tier("AC", 0, 22.2, direct=slow), tier("DC", 0, 22, direct=slow), tier("DC", 23, 49, direct=mid), tier("DC", 49.9, 400, direct=fast)])
    more = "* Tarif abonné + 1 €/h "
    day, night, ac, ac_night, more_ac, more_night = fill("Jusqu'au 31 décembre 2026 Tarifs TTC - bornes AC Puissance Abonné Non abonné et en itinérance 8h - 20h 20h - 8h 3,7 kVA - 7,4 kVA {} €/h {} €/h " + more + "Jusqu'à 22 kVA {} €/h {} €/h " + more + "Supérieur à 22 kVA {} €/h {} €/h Tarif abonné + 1 €/h", t.replace("–", "-"))
    say(t, "Tarification à l'heure (facturation à la minute)", "0,45 €/kWh 0,50 €/kWh Tarif additionnel après 30 min de charge (à la minute) 12 €/h 12 €/h")
    stay = lambda a, b: terms(late=[late(0, hourly(a + 1))]) if a == b else terms(late=[late(0, hourly(a + 1), "08:00", "20:00"), late(0, hourly(b + 1), "20:00", "08:00")])
    return network([tier("AC", 3.6, 7.6, direct=stay(day, night)), tier("AC", 7.6, 22.2, direct=stay(ac, ac_night)), tier("AC", 22.2, 44, direct=stay(more_ac, more_night)), tier("DC", 50, 400, direct=terms(.5, late=[late(30, .2)]))])


def connectandgo(limit, below, above=None, monthly="3"):
    """`limit`: kW between the two classes. A surcharge "without consumption" only counts the minutes after charging."""
    def read(t):
        t = re.sub("À partir dePuissance supérieure à 30 kW50kW", "Puissance supérieure à 30 kW", t)
        basis, both = "Le prix dépend de l'énergie délivrée et du temps de branchement", " par kWh entamé et {} € par minute"
        page = squeeze(t).replace(squeeze(basis) + ".", "").replace(squeeze(basis), "").replace("jusqu'à", "inférieureà").replace(".Puis", "Puis").replace(".Sur", "Sur").replace("minuteTarifs", "minute.Tarifs")
        found = {}
        for who, opening, start in (("direct", "SANS ABONNEMENT 0€ /mois et un prix de la charge selon l'usage Parfait pour démarrer ou pour un usage à la carte", "8h30"),
                                    ("abonnement", f"AVEC ABONNEMENT {monthly}€ /mois et un prix de la charge selon l'usage Idéal pour une utilisation régulière", "9h")):
            if squeeze(opening) not in page:
                raise ValueError(f"connect&go: {who} not found")
            piece = page.split(squeeze(opening), 1)[1].split("ABONNEMENT", 1)[0]
            one = lambda template: fill(template, piece)
            day = {"from": {"8h30": "08:30", "9h": "09:00"}[start], "to": "20:00"}
            kwh, minute = one(f"De {start} à 20h : {{}} €" + both)
            [dark] = one(f"De 20h à {start} : {{}} € par kWh entamé")
            energy = {"startedKwh": True, "hours": [{**day, "kwh": kwh, "perMinute": minute}, {"from": day["to"], "to": day["from"], "kwh": dark}]}
            fee = lambda pattern: re.search(pattern.replace(" ", ""), piece)
            slow = fee(rf"(?:inférieure à {limit} ?kW, )?[aA]près (\d)h de branchement, 0,(\d\d) ?€ par minute sans consommation")
            tiers = {below: terms(**energy, **({"late": [{**late(int(slow[1]) * 60, round(int(slow[2]) / 100, 2), day["from"], day["to"]), "phase": "idle"}]} if slow else {"afterUnknown": True}))}
            if above:
                values = fill(f"Puissance supérieure à {limit} kW {{}} €" + both, piece)
                quick = fee(rf"supérieure à {limit} ?kW, après (1h30|1h) de branchement, 0,(\d\d) ?€ par minute(?: de branchement)? sans consommation")
                if not quick:
                    raise ValueError("connect&go: surcharge of the fast points")
                everywhere = piece.count(squeeze(f"supérieure à {limit} kW, après")) == 2  # Printed with the night prices too.
                tiers[above] = terms(values[0], startedKwh=True, perMinute=values[1], late=[{**late(90 if quick[1] == "1h30" else 60, round(int(quick[2]) / 100, 2), *(() if everywhere else (day["from"], day["to"]))), "phase": "idle"}])
            found[who] = tiers
        return network([tier(kind, over, up_to, **{who: found[who][over, up_to] for who in found}) for over, up_to in ([below] + ([above] if above else [])) for kind in ("AC", "DC")], abonnement={"monthlyEur": float(monthly)})
    return read


def simone_fr(t):
    say(t, "** Nuit = 23h00 à 7h00")
    grid = "Abonnés* Coût au kWh : {} €/kWh Coût après charge (facturé à la minute) : {} €/h Non abonnés Coût au kWh : {} €/kWh Coût après charge (facturé à la minute) : Jour : {} €/h Nuit** : {} €/h "
    values = fill("Charge lente & normale (jusqu'à 22 kW) " + grid + "Charge rapide (supérieure à 23 kW) " + grid, t)
    yearly = fill("Tarif préférentiel pour les abonnés Simone et larecharge ** Nuit = 23h00 à 7h00 Abonnez-vous pour {}€ TTC par an", t)[0]

    def who(member, stay, other, day, night):
        return {"direct": terms(other, idle={"graceMinutes": 0, "hours": [{"from": "07:00", "to": "23:00", "eurPerMinute": hourly(day)}, {"from": "23:00", "to": "07:00", "eurPerMinute": hourly(night)}]}),
                "abonnement": terms(member, idle={"graceMinutes": 0, "eurPerMinute": hourly(stay)})}
    return network([tier("AC", 0, 22.2, **who(*values[:5])), tier("DC", 23, 400, **who(*values[5:]))], abonnement={"annualEur": yearly})


def ccvba_fr(t):
    member, other, member_night, night, stay, other_stay, cap, other_cap, yearly = fill(
        "A compter du 1er juin 2026 : Bornes AC (22kW) Abonnés* Non abonnés Journée (7h - 21h) {} €/kWh {} €/kWh Nuit (21h - 7h) {} €/kWh {} €/kWh Coût après charge (facturé à la minute) en journée (7h-21h) {} €/h {} €/h "
        "Plafond de paiement {}€ {}€ Badge supplémentaire 11,00€ - * Tarif préférentiel pour les abonnés Simone et larecharge Abonnez-vous pour {}€ TTC par an", t.replace("–", "-"))
    who = lambda day, dark, rate, most: terms(hours=[{"from": "07:00", "to": "21:00", "kwh": day}, {"from": "21:00", "to": "07:00", "kwh": dark}], idle={"graceMinutes": 0, "eurPerMinute": hourly(rate), "exempt": ["21:00", "07:00"]}, maximum=most)
    return network([tier("AC", 0, 22.2, direct=who(other, night, other_stay, other_cap), abonnement=who(member, member_night, stay, cap))], abonnement={"annualEur": yearly})


def wiiiz_fr(t):
    """Normal chargers: a first hour then started half hours by day, one price by night, in two zones."""
    t = t.replace("–", "-")
    day, night = " ☀️ Journée (7h - 23h) 1ère heure : {} € ", " 🌙 Nuit (23h - 7h) Forfait : {} € "
    more, half = "3h suivantes : {}€ ", "au-delà : {} € par tranche de 30 mn"
    town = fill("Zone urbaine - Centres - Bourgs Abonnés" + day + half + night + "Non abonnés" + day + half + night + "Zone de montagne", t)
    hills = fill("Zone de montagne - Parkings relais Aires de covoiturage - Stations de ski Abonnés" + day + more + half + night + "Non abonnés" + day + more + half + night, t)
    dark = lambda flat: {"from": "23:00", "to": "07:00", "flat": flat}
    urban = lambda first, step, flat: terms(stay=[{"from": "07:00", "to": "23:00", "tiers": [[0, first, 60], [60, step, 30]]}, dark(flat)])
    # "3h suivantes : 3 €" is the price of each of the three hours: an intermediary bills 3 € an hour there, its margin aside (2026-12-27).
    other = lambda first, next_hours, step, flat: terms(stay=[{"from": "07:00", "to": "23:00", "tiers": [[0, first, 60], [60, next_hours, 60], [240, step, 30]]}, dark(flat)])
    member, stay, usual, usual_stay, monthly = fill("Recharge rapide - DC (50 kW) Toutes les zones Abonnés Coût au kWh : {} €/kWh Coût après charge (facturé à la minute) : {} €/min Non abonnés Coût au kWh : {} €/kWh "
                                                    "Coût après charge (facturé à la minute) : {} €/min Abonnez-vous pour {}€ TTC par mois", t)
    idle = lambda rate: {"graceMinutes": 0, "eurPerMinute": rate}
    fast = tier("DC", 49, 51, direct=terms(usual, idle=idle(usual_stay)), abonnement=terms(member, idle=idle(stay)))
    return network({"urban": [tier("AC", 0, 22.2, direct=urban(*town[3:]), abonnement=urban(*town[:3])), fast], "other": [tier("AC", 0, 22.2, direct=other(*hills[4:]), abonnement=other(*hills[:4])), fast]},
                   abonnement={"monthlyEur": monthly})


def nice_fr(t):
    """Started hours up to 22 kVA, started quarters above. The park-and-ride car parks have their own line and are left out."""
    slow = ("CHARGE ≤ 22 kva TARIFS JOUR (8h à 20h) Première heure {} € Par heure supplémentaire%s au-delà de%s 1ère heure%s jusqu'à la 3è {} € Par heure supplémentaire, à partir de la 3è heure {} € "
            "Par heure supplémentaire, à partir de la 5è heure {} € TARIFS NUIT (20h-8h) Tarif horaire dès la 1ère heure {} € - plafonné à {} € ")
    fast = "CHARGE %s TARIFS JOUR & NUIT par quart d'heure, dès le 1er {} € par quart d'heure, au-delà du 3è {} € "
    quick = fast % "de 23 à 50 kva" + fast % "> 50 kva à 150 kva"
    member, visitor = fill(slow % ("", "", " et") + quick, t), fill(slow % (",", " la", "") + quick, t)
    monthly, = fill("Abonnement mensuel {} €", t)
    day = lambda v: terms(stay=[{"from": "08:00", "to": "20:00", "tiers": [[0, v[0], 60], [60, v[1], 60], [180, v[2], 60], [300, v[3], 60]]}, {"from": "20:00", "to": "08:00", "tiers": [[0, v[4], 60]], "cap": v[5]}], stayFromPlugIn=True)
    rate = lambda first, after: terms(stay=[{"from": "00:00", "to": "24:00", "tiers": [[0, first, 15], [45, after, 15]]}])
    bands = ((0, 22.2, day), (22.5, 50, lambda v: rate(*v[6:8])), (50, 400, lambda v: rate(*v[8:])))
    return network([tier(kind, a, b, direct=price(visitor), abonnement=price(member)) for a, b, price in bands for kind in ("AC", "DC")], abonnement={"monthlyEur": monthly})


def sded52_fr(t):
    """Two prices per kind of charger: with the Freshmile card kept for residents, and with any other."""
    price = lambda name, wait: (f"Bornes {name} {{}} € par kWh entamé De 8h à 21h : après {wait} de branchement, {{}}€ toutes les 15 minutes sans consommation d'énergie. "
                                "La tarification de stationnement continue tant que le véhicule reste branché. ")
    ac, ac_stay, dc, dc_stay = fill("Pour tout autre opérateur de recharge : " + price("AC (recharge accélérée)", "2 heures 30") + price("DC (recharge rapide)", "1 heure"), t)
    who = lambda kwh, minutes, block: terms(kwh, startedKwh=True, idle={"graceMinutes": 0, "connectedMinutes": minutes, "blockMinutes": 15, "blockEur": block, "exempt": ["21:00", "08:00"]})
    return network([tier("AC", 0, 22.2, direct=who(ac, 150, ac_stay)), tier("DC", 20, 400, direct=who(dc, 60, dc_stay))])


def sowatt_fr(t):
    kwh, = fill("Découvrir le prix sur les bornes Sowatt {} €/kWh en CB ou RFID* *Prix exprimé en TTC", t)
    return network([tier(kind, 0, 400, direct=terms(kwh)) for kind in ("AC", "DC")])


def emotum_fr(t):
    """The Paris hub alone: its page gives the price without subscription as the one the discount is counted from."""
    monthly, member, usual = fill("Pour seulement {} €/mois , profitez d’un tarif préférentiel de {} €/kWh ! ( soit une réduction de 35 % par rapport au tarif standard de {} €/kWh.)", t)
    say(t, "HUB EMOTUM - GARAGE HÔTEL PARIS XIV - 36 RUE FRIANT", "36 Points de Charge 200 kW")
    return network([tier("DC", 100, 400, direct=terms(usual), abonnement=terms(member))], abonnement={"monthlyEur": monthly})


def indigo_fr(t):
    """The card without monthly fee, beside the public price, which another collection already reads. Four towns have their own price."""
    session, kwh, rate, hours = fill("Frais de session de recharge à {} € {} €/kWh sans limite d'utilisation +{} €/min au-delà de {}h d'occupation de la borne Carte INDIGO Recharge offerte", t)
    own, minute = fill("* Pour Biarritz, Nevers, Saint-Germain-en-Laye et Tours la tarification en vigueur est de {} €/kWh + {} €/min.", t)
    say(t, "Villes concernées par ce tarif : - Biarritz - Nevers - Saint-Germain-en-Laye - Tours", "Tous les prix sont indiqués toutes taxes comprises")
    if kwh not in fill("À la Carte Paiement à la consommation {} € /kWh * au lieu de {} €/kWh (tarif public**)", t):
        raise ValueError("INDIGO: two prices for the same card")
    return network({"usual": [tier("AC", 0, 22.2, carte=terms(kwh, sessionFee=session, late=[late(int(hours * 60), rate)]))], "own": [tier("AC", 0, 22.2, carte=terms(own, perMinute=minute))]})


def effia_fr(t):
    """One price in the car parks of a list, printed in a document: read by a person, recognised by its digest."""
    picture(t, "b35790695e1be52bc49f7363cdbe7e2fc278bf9f6cfa4203aef76f51702d15be")
    kwh, fee = fill("au tarif unique* de {} €/kWh + {} €/session (frais d'accès au service)", t)
    say(t, "*Tarif valable sur une sélection de parkings", "Hors frais d’itinérance liés à votre fournisseur de carte de recharge électrique")
    names = set()
    for name in (Path(__file__).parent / "effia_parkings.txt").read_text(encoding="utf-8").splitlines():
        several = re.search(r"P\d(?: P\d)+", name)  # "P1 P2 P3" is one line for three car parks.
        names |= {name.replace(several[0], one) for one in several[0].split()} | {name} if several else {name}
    return {**network([tier(kind, 0, 400, direct=terms(kwh, sessionFee=fee)) for kind in ("AC", "DC")]), "stations": sorted(names)}


def leplein_fr(t):
    """Every station of the list prints its own prices: they must be the same everywhere."""
    say(t, "il n'y a ni abonnement ni frais cachés")
    found = {"slow": set(re.findall(r"Éco ≥ 22 kW (0,\d\d) ?€ ?/ ?kWh", t)), "fast": set(re.findall(r"Rapide 50-100 kW (0,\d\d) ?€ ?/ ?kWh", t)), "ultra": set(re.findall(r"Ultra 300-400 kW (0,\d\d) ?€ ?/ ?kWh", t))}
    if any(len(prices) != 1 for prices in found.values()) or not len(re.findall("Éco ≥ 22 kW", t)) == len(re.findall(r"Éco ≥ 22 kW 0,\d\d ?€ ?/ ?kWh", t)) >= 20:
        raise ValueError(f"Le Plein: the stations no longer share one price: {found}")
    slow, fast, ultra = (number(min(found[k])) for k in ("slow", "fast", "ultra"))
    return network([tier("AC", 0, 22.2, direct=terms(slow)), tier("DC", 49, 100, direct=terms(fast)), tier("DC", 299, 400, direct=terms(ultra))])


def dream_fr(t):
    kwh, = fill("Combien coûte une recharge de véhicule électrique ? Une recharge coûte {} € /kWh. Si le véhicule occupe la station alors que la recharge est terminée, une surfacturation sera prise en compte", t)
    return network([tier(kind, 0, 400, direct=terms(kwh, afterUnknown=True)) for kind in ("AC", "DC")])


def adp_fr(t):
    """Fast chargers are kept for taxis."""
    session, kwh = fill("Paiement par carte de recharge alizé ou par CB via QR code Tarif à l'acte Charge Normale Bornes 3,5kW {}€ d'accès au service + {}€ /kWh", t)
    return network([tier("AC", 0, 3.8, direct=terms(kwh, sessionFee=session))])


def marne_fr(t):
    """Members only. The page gives the fee after four hours by a bound, not a price."""
    day, dark, fast, fast_dark = (lambda x: (x[1], x[0], x[4], x[3]))(fill("Recharge normale (AC) {} € / kWh {} € / kWh {} € / kWh Recharge rapide (DC) {} € / kWh {} € / kWh 0,50 € / kWh", t))
    say(t, "Heures creuses (22h - 8h) Heures pleines (8h - 22h)".replace("-", "–"), "Le samedi et le dimanche, le tarif heures creuses s'étend jusqu'à 10h", "vous payez chaque kWh au tarif de l'heure à laquelle vous le consommez")
    who = lambda a, b, **more: terms(hours=[{"from": "22:00", "to": "08:00", "kwh": b}, {"from": "08:00", "to": "22:00", "kwh": a, "days": [1, 2, 3, 4, 5]},
                                            {"from": "08:00", "to": "10:00", "kwh": b, "days": [0, 6]}, {"from": "10:00", "to": "22:00", "kwh": a, "days": [0, 6]}], **more)
    return network([tier("AC", 0, 22.2, direct=who(day, dark, afterUnknown=True)), tier("DC", 21, 60, direct=who(fast, fast_dark))])

def epinal_fr(t):
    """A trial for the members of two towns, on the normal chargers."""
    say(t, "MODULO expérimente un tarif préférentiel de nuit pour ses abonnés sur les bornes d'Épinal et de Gérardmer")
    day, dark = fill("De 22 h à 8 h, le kWh passe de {} € à {} €", t)
    return network([tier("AC", 0, 22.2, direct=terms(hours=[{"from": "08:00", "to": "22:00", "kwh": day}, {"from": "22:00", "to": "08:00", "kwh": dark}], afterUnknown=True))])


def passpass_fr(t):
    """Prices printed in a picture, by class of charging station; the class of each station is only shown on the station.
    Every started minute and kilowatt-hour is due. The card of the "abonné" column is free. Its price at the normal stations
    is left out: two late fees, one of them capped by night, which the engine cannot total."""
    say(t, "Tarifs à partir du 1er avril 2025", "Tout palier temporel ou de puissance (kWh) entamé est dû")
    picture(t, PASSPASS)
    whole = lambda kwh, *fees: terms(kwh, startedKwh=True, late=list(fees))
    normal = {"direct": whole(.38, late(180, .08, "07:00", "21:00"), late(180, .02, "21:00", "07:00"))}
    fast = lambda minutes: {"direct": whole(.51, late(minutes, .4)), "abonne": whole(.44, late(minutes, .2))}
    long = {"direct": whole(.38, {**late(840, hourly(.2)), "stepMinutes": 60}), "abonne": whole(.32, {**late(840, hourly(.1)), "stepMinutes": 60})}
    ac, dc = (lambda prices: tier("AC", 0, 44, **prices)), (lambda prices: tier("DC", 20, 200, **prices))
    return network({"normal": [ac(normal), dc(normal)], "normal and rapid": [ac(normal), dc(fast(90))], "normal and ultra-rapid": [ac(normal), dc(fast(45))], "long stay": [ac(long)]}, abonne={"monthlyEur": 0})


def gmob_fr(t):
    """Public chargers of Guadeloupe. The prices are printed in a picture."""
    say(t, "Tarifs applicables", "s'appliquent aux utilisateurs ayant sélectionné une carte bancaire sur l'application mobile gmob comme mode de paiement")
    picture(t, GMOB)
    return network([tier("AC", 0, 22.2, direct=terms(.58, late=[late(240, .1)])), tier("DC", 20, 30, direct=terms(.58, late=[late(120, .1)]))])


def montsaintmichel_fr(t):
    """The driver chooses the mode at the charger: the usual one is kept, not the slow "Éco". A fee after charging exists without its amount."""
    kwh, fast = fill("Parking P7bis : Borne de recharge standard (aussi appelée E Smart, prise Type 2) : Mode Éco avec une puissance de 3,7 kW : 0,30€/kWh "
                     "Mode Normal et Boost avec une puissance allant de 7,4 à 22 kW : {}€/kWh Borne de recharge rapide (aussi appelée E Fast, prise Type 2 CCS) : "
                     "Recharge rapide avec une puissance allant de 0 à 150kW : {}€ kWh", t)
    say(t, "à laquelle peut s'ajouter une surtaxe en cas de stationnement prolongé après la fin de la charge")
    return network([tier("AC", 7, 22.2, direct=terms(kwh, afterUnknown=True)), tier("DC", 20, 150, direct=terms(fast, afterUnknown=True))])


def metpark_fr(t):
    """Subscription for the car parks of Bordeaux. The price without it is only shown at the car park."""
    say(t, "Proposé à 5 € par mois, cet abonnement donne accès à des tarifs préférentiels", "se déclenchent si le véhicule est toujours connecté au chargeur 30 minutes après la fin de la recharge",
        "se déclenchent si le véhicule est toujours connecté au chargeur 45 min après le début de la session")
    day, idle, night, slow, slow_late, fast, fast_late = fill(
        "uniquement dans les parkings METPARK - Bordeaux Bornes 7 kW - Jour (8h-20h) : {} €/kWh + {} €/min. de frais d'inactivité* Bornes 7 kW - Nuit (20h-8h) : {} €/kWh "
        "Bornes 50 kW : {} €/kWh + {} €/min. de frais de rotation** Bornes 200 kW : {} €/kWh + {} €/min. de frais de rotation**", t)
    hours = [{"from": "08:00", "to": "20:00", "kwh": day}, {"from": "20:00", "to": "08:00", "kwh": night}]
    return network([tier("AC", 0, 7.5, abonnement=terms(hours=hours, idle={"graceMinutes": 30, "eurPerMinute": idle, "exempt": ["20:00", "08:00"]})),
                    tier("DC", 20, 50, abonnement=terms(slow, late=[late(45, slow_late)])), tier("DC", 150, 200, abonnement=terms(fast, late=[late(45, fast_late)]))], abonnement={"monthlyEur": 5})


def lyonairport_fr(t):
    """One page per car park: bank card at the charger or by QR code. A car park whose page prints no price has none."""
    zones, points, kinds = {}, {}, {"Lente": ("AC", 0, 7.5), "Rapide": ("DC", 20, 50), "Ultra-rapide": ("DC", 50, 200)}
    for page, words in re.findall(r"\[page (\S+)\] (.*?)(?=\[page |$)", t):
        found = re.search(r"Bornes disponibles (\d+) Bornes Recharge (.*?) Prix (.*?) Attention : le tarif affiché concerne uniquement les paiements CB \(QR code ou TPE selon la borne\)", words)
        if not found:
            continue
        row = r"(Lente|Rapide|Ultra-rapide) (\d,\d\d) €/kWh(?: \+(\d,\d\d) €/(jour|min) après (24h|45min))?"
        if re.sub(row, "", found[3]).strip():
            raise ValueError(f"Lyon airport: wording changed: {found[3][:200]}")
        rows = []
        for name, kwh, fee, unit, after in re.findall(row, found[3]):
            if fee and (unit, after) not in (("jour", "24h"), ("min", "45min")):
                raise ValueError(f"Lyon airport: fee not understood: {fee} {unit} {after}")
            fees = [] if not fee else [{**late(1440, round(number(fee) / 1440, 6)), "stepMinutes": 1440}] if unit == "jour" else [late(45, number(fee))]
            rows.append(tier(*kinds[name], direct=terms(number(kwh), late=fees or None)))
        zones[page], points[page] = rows, int(found[1])
    if not zones:
        raise ValueError("Lyon airport: no car park with a price")
    return {"zones": zones, "plans": {}, "declared": points}


PASSPASS, GMOB = "d6728c1c9ee8822226713deac485a31eb816f9b150f5fa3b3675246ef900e98b", "bcd30cd003bd174557124d607a5353890d170eed794ca2c49e3142e1c6895b4b"
SOREGIES, SEY = "e7cc74274b4947c95c5ef39b3f3262094a04697d67eca4329381bf6e46207e84", ("6342918380037d6411c394fe469a7deff3ebbe33c97e543723ea93a012994e84", "09278990ddd2b0e5389f06cab0842b23a49593e00db0122d761c43b06a11890b")
alize = r'"(https://alizecharge\.com/app/uploads/sites/\d+/[^"\s]+?%s[^"\s]*?\.(?:png|jpe?g))"'
QWELLO = "https://tariff-locations-file-production.s3.eu-central-1.amazonaws.com/tariff-view.json"
CARDS = {
    "mobive_fr": ("https://mobive.fr/nos-offres-et-tarifs/", mobive_fr),
    "mobisdec_fr": ("https://mobisdec.fr/", mobisdec_fr),
    "echarge50_fr": ("https://www.e-charge50.fr/", echarge50_fr),
    "ouestcharge_fr": ("https://ouestcharge.fr/tarifs-borne-ouest-charge/", ouestcharge_fr),
    "morbihan_fr": ("https://morbihan-energies.fr/particulier/reseau-departemental-de-bornes-de-recharge/", morbihan_fr),
    "te80_fr": ("https://www.te80.fr/nos-actions/amenagement-du-territoire/mobilite-propre", te80_fr),
    "rouen_fr": ("https://www.metropole-rouen-normandie.fr/vehicules-electriques/bornes-de-recharge-mobi", rouen_fr),
    "ardenne_fr": ("https://ardenne-metropole.fr/bornes-de-recharge/", ardenne_fr),
    "aube_fr": ("https://chargelec.sde-aube.fr/", aube_fr),
    "sdehg_fr": ("https://www.sdehg.fr/mobilite-electrique/", sdehg_fr),
    "ecocharge77_fr": ("https://ecocharge77.fr/tarifs/", ecocharge77_fr),
    "volti_fr": ("https://volti.fr/tarifs/", volti_fr),
    "evadea_fr": ("https://www.e-vadea.fr/fr/tarifs", evadea_fr),
    "syder_fr": ("https://www.syder.fr/missions/syder-nos-missions-mobilite-electrique/", syder_fr),
    "sey_fr": ("https://www.sey78.fr/activites-du-sey/les-bornes-de-recharge", sey_fr),
    "soregies_fr": ("https://www.soregies.fr/grille-tarifaire/", soregies_fr),
    "sigeif_fr": ("https://www.sigeif.fr/comment-et-ou-recharger-votre-vehicule-electrique", sigeif_fr),
    "tarnais_fr": ("https://alizecharge.com/partenaires/le-plein-tarnais/", tarnais_fr),
    "aqui_fr": ("https://aqui.alizecharge.com/offres-tarifs/", aqui_fr),
    "te53_fr": ("https://te53.alizecharge.com/", te53_fr),
    "regard_fr": ("https://regard-charge.fr/tarifs", regard_fr),
    "modulo_fr": ("https://modulo-energies.fr/abonnement-bornes-de-recharge-usagers/", modulo_fr),
    "alterbase_fr": ("https://www.seolis.net/alterbase/nos-tarifs/", alterbase_fr),
    "te61_fr": ("https://te61.fr/mobilite-durable/bornes-de-recharge/", te61_fr),
    "larecharge_fr": ("https://www.evzen.com/fr/reseau-larecharge", larecharge_fr),
    "grandlyon_fr": ("https://izivia.com/installation-bornes-de-recharge/lyon-borne-de-recharge", grandlyon_fr),
    "lidl_fr": ("https://www.lidl.fr/c/e-mobilite-faq/s10037617", lidl_fr),
    "ilewatt_fr": ("https://ilewatt.fr/fr/offers", ilewatt_fr),
    "saemes_fr": ("https://www.saemes.fr/fr/bornes-de-recharge-vehicules-electriques", saemes_fr),
    "easycharge_fr": ("https://www.easycharge-services.com/tarifsetpaiement", easycharge_fr),
    "sydev_fr": ("https://www.sydev-vendee.fr/mobilite-durable/bornes-de-recharge-pour-vehicules-electriques/", sydev_fr),
    "metropolis_fr": ("https://www.metropolis-recharge.fr/", metropolis_fr),
    "labornebleue_fr": ("https://labornebleue.fr/tarifs/", labornebleue_fr),
    "simone_fr": ("https://www.evzen.com/fr/reseau-simone", simone_fr),
    "ccvba_fr": ("https://www.evzen.com/fr/reseau-simone", ccvba_fr),
    "wiiiz_fr": ("https://www.evzen.com/fr/reseau-wiiiz", wiiiz_fr),
    "nice_fr": ("https://prisedenice.fr/api/download/63d150d152e0ca3478b4ea78", nice_fr),
    "sded52_fr": ("https://www.sded52.fr/tarifs-en-vigueur", sded52_fr),
    "indigo_fr": ("https://www.indigoneo.fr/fr/recharge-electrique", indigo_fr),
    "effia_fr": ("https://www.effia.com/electrique", effia_fr),
    "emotum_fr": ("https://e-motum.net/hub-e-motum-parix-xiv/", emotum_fr),
    "passpass_fr": ("https://passpasselectrique.fr/fr/tarifs/", passpass_fr),
    "gmob_fr": ("https://www.gmob.fr/le-reseau-symeg", gmob_fr),
    "montsaintmichel_fr": ("https://montsaintmichel.gouv.fr/acceder-au-mont-saint-michel/horaires-et-tarifs", montsaintmichel_fr),
    "metpark_fr": ("https://direction-france.totalenergies.fr/nos-communiques-de-presse/metpark-totalenergies-franchissent-le-cap-des-1-000-places-de-recharge", metpark_fr),
    "lyonairport_fr": ("https://store.lyonaeroports.com/", lyonairport_fr),
    "sowatt_fr": ("https://www.sowattsolutions.com/carte-de-recharge-sowatt/", sowatt_fr),
    "leplein_fr": ("https://leplein.fr/", leplein_fr),
    "dream_fr": ("https://www.dream-energy.fr/support-faq/", dream_fr),
    "adp_fr": ("https://alizecharge.com/partenaires/adp/", adp_fr),
    "moduloepinal_fr": ("https://modulo-energies.fr/heures-creuses-modulo-lance-un-tarif-de-nuit-avantageux-a-epinal-et-gerardmer/", epinal_fr),
    "modulomarne_fr": ("https://modulo-energies.fr/le-siem-51-passe-au-tarif-jour-nuit-modulo/", marne_fr),
    **{f"cag{key}_fr": (f"https://{host}.connectandgo.fr/tarifs/", connectandgo(*limits)) for key, host, *limits in (
        ("metz", "eurometropolemetz", 25, (0, 25), (25, 400)), ("pompey", "bassinpompey", 30, (0, 29.9), (30.1, 400)), ("mad", "madetmoselle", 30, (0, 29.9), (30.1, 400)),
        ("madon", "mosellemadon", 30, (0, 29.9), (30.1, 400)), ("vermois", "seletvermois", 30, (0, 29.9), (30.1, 400)), ("saintois", "paysdusaintois", 30, (0, 29.9)), ("maizieres", "maizieres-les-metz", 30, (0, 29.9)))},
    "qwello_fr": (QWELLO, qwello("FRA", "FRQWC")),
    "qwello_de": (QWELLO, qwello("DEU", "DE(?:QRM|QWC)")),
    "reveo_fr": ("https://reveocharge.com/wp-admin/admin-ajax.php?action=get_region_map", reveo_fr),
}
# Pictures and documents that hold the prices, read by their digest.
LINKED = {
    "passpass_fr": r'"(https://passpasselectrique\.fr/wp-content/uploads/[^"\s]*tarif[^"\s]*?\d\.png)"', "gmob_fr": r'"((?:https://www\.gmob\.fr)?/web/image/[^"\s]*Symeg[^"\s]*?\.(?:png|webp|jpe?g)[^"\s]*)"',
    "effia_fr": r'href="(https://www\.effia\.com/sites/default/files/[^"]*Parkings[^"]*IRVE[^"]*\.pdf)"',
    "ecocharge77_fr": alize % "[Tt]arif", "volti_fr": alize % "tarif-volti",
    "evadea_fr": r'((?:https?://www\.e-vadea\.fr)?/storage/text_images/[^"\'\s]+\.(?:png|jpe?g))', "syder_fr": r'"(https://www\.syder\.fr/wp-content/uploads/[^"\s]*tarif[^"\s]*\.png)"',
    "sey_fr": r'"((?:https://www\.sey78\.fr)?/images/2_ACTIVITES_DU_SEY/3_Les-bornes-de-recharge/Tarifs_\d\d_kw[^"\s]*\.png)', "soregies_fr": r'(https:(?:\\?/){2}www\.soregies\.fr(?:\\?/)wp-content[^"\s&]*?mobilites[^"\s&]*?\.pdf)',
}

# Cards whose prices are printed car park by car park: the pages read after the first one, named in the text by "[page …]".
AIRPORT = "https://store.lyonaeroports.com/"
SITES = {"lyonairport_fr": {"P0": AIRPORT + "informations-parking-zero", "P2": AIRPORT + "informations-parking-deux", "P3": AIRPORT + "informations-parking-trois", "P4": AIRPORT + "informations-parking-quatre",
                            "P5": AIRPORT + "informations-parking-cinq", "P3-electrique": AIRPORT + "offres-parkings/parking-trois-bornes-electriques",
                            "P4-electrique": AIRPORT + "offres-parkings/parking-bornes-electriques", "P5-electrique": AIRPORT + "offres-parkings/parking-cinq-bornes-electriques"}}


def quoted(script):
    """Every sentence of a page drawn by its own script, whatever its quotes."""
    found = re.findall(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`((?:[^`\\]|\\.)*)`', script)
    escape = lambda m: chr(int(m[1] or m[2], 16)) if m[1] or m[2] else " " if m[3] in "nrt" else m[3]
    return " ".join(re.sub(r"\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|(.))", escape, "".join(x)) for x in found if re.search(r"[ €]", "".join(x)))


def reveo_words(model, text):
    """The regions and the tables of the network's own map, one after the other."""
    data = model["data"]
    return " ".join([*(f"[region {r['id']} {r['tarif_id']}]" for r in data["regions"] if r["active"]), *(f"[tariff {x['id']}] {text(x['content'])}" for x in data["tarifs"])])
