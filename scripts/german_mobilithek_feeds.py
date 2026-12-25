#!/usr/bin/env python3
"""Open AFIR feeds of the German national access point (Mobilithek) that MobiData BW does not republish.

Files under the portal's "free use, open data" terms, that the portal itself offers for download without an account. The licence and the public access are
checked at every reading; a feed that asks for a contract is never read. Same shape as the feeds of german_nap_ocpi.
"""
import collections, datetime, gzip, hashlib, json, math, sys, time, urllib.error, urllib.request

PORTAL = "https://mobilithek.info/"
OFFERS = {
    "mobilithek_eround": {"offer": "961625658278940672", "name": "eRound (Hamburger Energienetze)", "minimum": 12000},
    "mobilithek_gridco": {"offer": "984104561811357696", "name": "Grid & Co.", "minimum": 1200},
    # No price, but every charging point; its state file is a full picture, the others only send changes.
    "mobilithek_qwello": {"offer": "972963216296222720", "name": "Qwello Deutschland GmbH", "minimum": 1500, "states": "972966368902897664"},
}
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; open-data-reader/1.0)", "Accept": "*/*", "Accept-Encoding": "gzip"}
# The published price depends on the way to pay: terminal first, then QR code, then the operator's app.
PAYMENT = ("paymentDebitCard", "paymentCreditCard", "qrCode")
FLAT, SITE_RADIUS = {"basePrice", "flatRate"}, 100


def fetch(url, sleep=time.sleep):
    for wait in (10, 40, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=240) as reply:
                raw = reply.read()
            return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        except urllib.error.HTTPError as error:  # A refusal is final; only an outage is tried again.
            if error.code < 500 or wait is None:
                raise
        except OSError:
            if wait is None:
                raise
        sleep(wait)


def publication(ident):
    return f"{PORTAL}mdp-api/mdp-conn-server/v1/publication/{ident}/file/noauth"


def text(value):
    return next((" ".join(str(v["value"]).split()) for v in (value or {}).get("values") or [] if v.get("value")), None)


def organisation(owner):
    return text(((owner or {}).get("afacAnOrganisation") or {}).get("name"))


def nodes(value, name):
    """Every object published under this name, at any depth."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k == name:
                yield from v if isinstance(v, list) else [v]
            else:
                yield from nodes(v, name)
    elif isinstance(value, list):
        for v in value:
            yield from nodes(v, name)


def window(period):
    """Local hours of a price, or None when it holds the whole day."""
    hours = [(d["startTimeOfPeriod"][:5], d["endTimeOfPeriod"][:5]) for v in (period or {}).get("validPeriod") or [] for d in v.get("recurringTimePeriodOfDay") or []]
    return None if not hours or any(a == "00:00" and b in ("23:59", "24:00", "00:00") for a, b in hours) else hours[0]


def tariff(rates, now):
    """One ad hoc rate in OCPI terms. An amount that is the same at any time is given once; None when it cannot be read."""
    rates = [r for r in rates if (r.get("ratePolicy") or {}).get("value") == "adHoc" and r.get("applicableCurrency") == ["EUR"] and r.get("energyPrice")]
    if not rates:
        return None
    means = lambda r: {m.get("value") for m in (r.get("payment") or {}).get("paymentMeans") or []}
    rate = min(rates, key=lambda r: next((i for i, m in enumerate(PAYMENT) if m in means(r)), len(PAYMENT)))
    found, bases = collections.defaultdict(list), set()
    for p in rate["energyPrice"]:
        kind, value = p["priceType"]["value"], p["value"]
        period, when = p.get("overallPeriod") or {}, p.get("timeBasedApplicability") or {}
        moment = lambda key: datetime.datetime.fromisoformat(period[key].replace("Z", "+00:00")) if period.get(key) else None
        if (moment("overallStartTime") or now) > now or (moment("overallEndTime") or now) < now:
            continue
        rules = {}
        if when.get("fromMinute"):
            rules["min_duration"] = round(when["fromMinute"] * 60)
        if when.get("toMinute") is not None:
            rules["max_duration"] = round(when["toMinute"] * 60)
        hours = window(period)
        if hours:
            rules.update(start_time=hours[0], end_time=hours[1])
        bases.add(p.get("taxIncluded"))
        if p.get("taxRate") not in (None, 19):
            return None
        if kind == "pricePerKWh":
            found["ENERGY"].append((round(value, 4), rules, p.get("priceCap")))
        elif kind in FLAT:
            found["FLAT"].append((round(value, 4), rules, None))
        elif kind == "pricePerMinute":
            found["TIME"].append((round(value * 60, 4), rules, p.get("priceCap")))
        else:
            return None
    if not found["ENERGY"] or bases not in ({True}, {False}):
        return None
    elements = []
    for kind, parts in found.items():
        if kind != "TIME" and len({v for v, _, _ in parts}) == 1:
            parts = [(parts[0][0], {}, next((c for _, _, c in parts if c), None))]
        for value, rules, cap in parts:
            component = {"type": kind, "price": value, **({"price_cap": cap} if cap and value else {})}
            elements.append({"price_components": [component], **({"restrictions": rules} if rules else {})})
    return {"currency": "EUR", "tax_included": "YES" if bases == {True} else "NO", "elements": elements}


def evse_id(point):
    for e in point.get("externalIdentifier") or []:
        kind = e.get("typeOfIdentifier") or {}
        if "evseId" in (kind.get("value"), kind.get("extendedValueG")) and e.get("identifier"):
            return e["identifier"].strip()
    return None


def spot(station):
    point = (station.get("locationReference") or {}).get("locPointLocation") or {}
    c = (point.get("pointByCoordinates") or {}).get("pointCoordinates") or {}
    more = (point.get("locLocationExtensionG") or {}).get("FacilityLocation") or {}
    lines = {(line.get("type") or {}).get("value"): text(line.get("text")) for line in (more.get("address") or {}).get("addressLine") or []}
    address = " ".join(v for v in (lines.get("street"), lines.get("houseNumber")) if v)
    fields = {"address": address, "postal_code": (more.get("address") or {}).get("postcode"), "city": text((more.get("address") or {}).get("city"))}
    return [c["latitude"], c["longitude"]] if c.get("latitude") and c.get("longitude") else None, {k: v for k, v in fields.items() if v}


def convert(static, states, now):
    """Locations, tariffs and links, in the shape of the other national feeds."""
    live = {}
    for s in nodes(states, "aegiElectricChargingPointStatus") if states else ():
        live[s["reference"]["idG"]] = {"state": s["status"]["value"].upper(), "stateAt": s.get("lastUpdated")}
    places, tariffs, links, unread = [], {}, collections.defaultdict(set), collections.Counter()
    for site in nodes(static, "energyInfrastructureSite"):
        groups = []
        for station in site.get("energyInfrastructureStation") or []:
            (where, address), (site_where, site_address) = spot(station), spot(site)
            where, address = where or site_where, address or site_address
            operator = organisation(station.get("operator")) or organisation(site.get("operator"))
            if where is None or not operator:
                unread["station without place or operator"] += 1
                continue
            near = lambda g: g["operator"]["name"] == operator and math.hypot((g["coordinates"][0] - where[0]) * 111200, (g["coordinates"][1] - where[1]) * 111200 * math.cos(math.radians(where[0]))) <= SITE_RADIUS
            group = next((g for g in groups if near(g)), None)
            if group is None:
                group = {"original_id": site["idG"] if not groups else station["idG"], **address, "coordinates": where, "operator": {"name": operator}, "evses": []}
                groups.append(group)
            for point in nodes(station.get("refillPoint"), "aegiElectricChargingPoint"):
                ident = evse_id(point)
                if not ident:
                    unread["point without identifier"] += 1
                    continue
                current = ((point.get("currentType") or {}).get("value") or "").upper()
                plugs = [{"standard": ((c.get("connectorType") or {}).get("value") or "").upper(), "type": "DC" if current == "DC" else None, "power": c.get("maxPowerAtSocket")} for c in point.get("connector") or []]
                group["evses"].append({"id": ident, **live.get(point["idG"], {}), "connectors": plugs})
                rates = [r for energy in point.get("electricEnergy") or [] for r in energy.get("energyRate") or []]
                price = tariff(rates, now)
                if price is None:
                    unread["rate not readable" if rates else "no rate"] += 1
                    continue
                name = hashlib.sha256(json.dumps(price, sort_keys=True).encode()).hexdigest()[:20]
                tariffs[name] = price
                links[name].add(ident)
        places += [g for g in groups if g["evses"]]
    return places, tariffs, [{"tariff": t, "audience": "AD_HOC_PAYMENT", "evses": sorted(e)} for t, e in sorted(links.items())], dict(unread)


def read_feeds(now, read=fetch):
    """{uid: feed} for every open offer. One whose terms changed is no longer read; one missing or cut short refuses the
    whole reading, yesterday's stays."""
    feeds = {}
    for uid, offer in OFFERS.items():
        about = read(f"{PORTAL}mdp-api/mdp-msa-metadata/v2/offers/{offer['offer']}")
        named = about.get("standardLicense")
        free = str(about.get("rights")).endswith("#LICENSE_FREE_USE_OPEN_DATA") and not about.get("conditionForUse") and not about.get("customLicenseAsResource")
        if not free or named and not named.endswith("/cc-zero") or not str(about.get("accessRights")).endswith("/PUBLIC") or (about.get("contractOffer") or {}).get("providerApprovalRequired") is not False:
            print(f"::warning::{uid} is no longer published as open data: left out", file=sys.stderr, flush=True)
            continue
        static = read(publication(offer["offer"]))
        places, tariffs, links, unread = convert(static, offer.get("states") and read(publication(offer["states"])), now)
        if sum(len(p["evses"]) for p in places) < offer["minimum"]:
            raise ValueError(f"{uid}: incomplete file")
        stamp = ((static.get("payload") or {}).get("aegiEnergyInfrastructureTablePublication") or {})["publicationTime"]
        feeds[uid] = {"name": offer["name"], "offer": f"{PORTAL}offers/{offer['offer']}", "licence": "cc-zero" if named else "open-data", "attribution": offer["name"], "updatedAt": stamp, "locations": places, "tariffs": tariffs, "links": links, "unread": unread}
        del static
    return feeds
