"""Prices shown station by station on IZIVIA's public map, for the networks it runs (Q-Park, IKEA, Système U, Limoges…).

The map asks to slow down after an hour of reading (28/12/2026): one question a second, a part of the stations each day, the
largest first, and what was read before is kept. The text of the operator is kept word for word: its meaning is settled by the
reader. Only stations of the national register are asked for, and no account is used.
"""
import math, re, urllib.parse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import izivia_fast_probe
from izivia_fast_probe import request

# Families of register codes: FR OTH E OTHR…, FR QPK E QPRK… Company car parks (IZIG) and the networks already read elsewhere are left out.
FAMILIES = {"OTHR", "QPRK", "IKEA", "OAZS", "IZIM", "FRAI", "SENT", "LIMO", "UNIB", "AUCH", "IMAX", "LVPR", "LFRE"}
FILTERS = {"chargingConnectors": [], "supportsAutocharge": False, "onlyTwentyFourSeven": False, "onlyAvailable": False, "capabilityTypes": [], "marketingNetworkIds": []}
CODE = re.compile(r"FR[A-Z0-9]{3}E(" + "|".join(sorted(FAMILIES)) + r")\d+")
NEAR = 150
PACE, QUESTIONS, NEIGHBOURS = 1.0, 2000, 10  # seconds between questions, questions a day, places of the map asked for one station
WAYS = 3  # ways of writing a price known to words()
AGAIN, MAP_AGAIN, FORGOTTEN = timedelta(days=6), timedelta(days=30), timedelta(days=25)


def metres(a, b, c, d):
    return math.hypot(a - c, (b - d) * math.cos(math.radians(a))) * 111195


def ask(stop, path, method="GET", body=None):
    status, answer = request(path, method, body)
    if status in (401, 403, 429):
        raise stop(status, None)
    return status, answer


def markers(stop):
    """Every place of the map, by overlapping squares. An answer is cut at 10,000 places: such a square is read again in four."""
    found, largest, seen = {}, 0, Counter()
    todo = [(-5 + 1.15 * column, 41.4 + .9 * row, 8) for row in range(12) for column in range(14)]
    while todo:
        lng, lat, zoom = todo.pop()
        status, answer = ask(stop, "map/markers", "POST", {"square": {"centerLng": round(lng, 5), "centerLat": round(lat, 5), "zoom": zoom}, "filters": FILTERS})
        if status != 200 or not isinstance(answer, list):
            raise ValueError(f"IZIVIA map square: HTTP {status}")
        seen[zoom] += 1
        found.update({m["id"]: (m["pos"][1], m["pos"][0]) for m in answer if isinstance(m, dict) and len(m.get("pos") or []) == 2})
        if len(answer) < 10000:
            largest = max(largest, len(answer))
        elif zoom == 13:
            raise ValueError("IZIVIA map square cut short")
        else:
            part = 2 ** (zoom - 8) * 4
            todo += [(lng + x * 1.15 / part, lat + y * .9 / part, zoom + 1) for x in (-1, 1) for y in (-1, 1)]
    return found, largest, dict(sorted(seen.items()))


def said(items):
    out = []
    for item in items:
        for value in item.get("rawPricingInfos") or item.get("pricingInfos") or []:
            value = " ".join(str(value).split())
            if value and value not in out:
                out.append(value)
    return out


def anyone(item):
    """No subscription is needed: none is named, or the pass without a subscription (« ACCESS ») is among them."""
    return item.get("subscriptionNames") == "" or "ACCESS" in str(item.get("subscriptionNames") or "").split(", ")


def words(items):
    """The price of the place itself, never the one kept for subscribers. The map writes it in three ways: for the place, for
    each kind of pass, or for each charger when their powers differ. Returns (words of the place, [chargers, their words])."""
    items = [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []
    place = said(i for i in items if i.get("itemType") == "charging_location")
    passes = [i for i in items if i.get("itemType") == "subscription" and anyone(i)]
    place = place or said(i for i in passes if i.get("structureType") == "leaf")
    chargers = [c for i in passes for c in i.get("chargingStations") or []]
    if place or not chargers or any(c.get("itemType") != "charging_station" or c.get("structureType") != "leaf" or not c.get("chargingStationNames") for c in chargers):
        return place, []
    return [], sorted(([sorted(map(str, c["chargingStationNames"])), said([c])] for c in chargers), key=lambda c: c[0])


def place(stop, ident, spot, wanted):
    """One place of the map, with its prices if it holds one of the wanted (family, digits)."""
    status, detail = ask(stop, f"charging-locations/{ident}", "POST", {"filters": FILTERS})
    if status != 200 or not isinstance(detail, dict):
        return "unreadable", None, set()
    legacy = str(detail.get("legacyId") or "").split("*")
    held = {(f, d) for f, d in wanted if len(legacy) > 4 and legacy[3] == f and legacy[4].isdigit() and d.startswith(legacy[4]) and d != legacy[4]}
    if not held:
        return "another place", None, held
    query = {k: v for k, v in (("legacyId", detail.get("legacyId")), ("stationEmipId", detail.get("firstStationEmipId"))) if v}
    status, items = ask(stop, f"charging-locations/{ident}/pricing-info-items?" + urllib.parse.urlencode(query))
    if status != 200:
        return "unreadable", None, set()
    found, chargers = words(items)
    state = "priced" if found else "priced charger by charger" if chargers else "written another way" if items else "without a price"
    return state, {"id": ident, "family": legacy[3], "number": legacy[4], "name": detail.get("name"), "lat": spot[0], "lon": spot[1], "texts": found, **({"chargers": chargers} if chargers else {})}, held


def neighbours(found, sites):
    """The places of the map around each station, nearest first: [[identifier, latitude, longitude], ...]."""
    cells = defaultdict(list)
    for ident, at in found.items():
        cells[round(at[0], 2), round(at[1], 2)].append((ident, at))
    near = {}
    for lat, lon in sites:
        close = sorted((metres(lat, lon, *at), str(ident), ident, *at) for i in (-1, 0, 1) for j in (-1, 0, 1) for ident, at in cells.get((round(lat + i / 100, 2), round(lon + j / 100, 2)), ()))
        near[f"{lat},{lon}"] = [list(c[2:]) for c in close if c[0] <= NEAR][:NEIGHBOURS]
    return near


def collect(stop, iso, rows, spot, key, before):
    izivia_fast_probe._MIN_INTERVAL_SECONDS = PACE
    sites = defaultdict(set)
    for row in rows:
        code = CODE.fullmatch(key(row.get("id_pdc_itinerance")))
        if code:
            try:
                sites[spot(row)].add((code[1], key(row["id_pdc_itinerance"])[len("FRXXXE") + len(code[1]):]))
            except (ValueError, KeyError, TypeError):
                continue
    if not 1000 <= len(sites) <= 9000:
        raise ValueError(f"IZIVIA register scope: {len(sites)} places")
    now = iso()
    age = lambda at: datetime.fromisoformat(now.replace("Z", "+00:00")) - datetime.fromisoformat(at.replace("Z", "+00:00"))
    places = {p["id"]: p for p in before.get("places", []) if age(p["at"]) < FORGOTTEN}
    done = {k: at for k, at in before.get("done", {}).items() if age(at) < FORGOTTEN}
    near, mapped, report = before.get("near"), before.get("mapAt"), {}
    if before.get("ways") != WAYS:  # Read before the other ways of writing were known.
        silent = {i for i, p in places.items() if not p["texts"]}
        done = {k: at for k, at in done.items() if not silent.intersection(n[0] for n in (near or {}).get(k, ()))}
    names = {f"{lat},{lon}": codes for (lat, lon), codes in sites.items()}
    if not near or age(mapped) > MAP_AGAIN:
        found, largest, squares = markers(stop)
        near, mapped, report = neighbours(found, sites), now, {"map places": len(found), "largest square": largest, "squares": squares}
    # Stations never read first, the largest of them before; then the oldest readings.
    todo = sorted((n for n in names if near.get(n) and (n not in done or age(done[n]) > AGAIN)), key=lambda n: (done.get(n, ""), -len(names[n]), n))
    seen, asked, slowed = Counter(), 0, False
    try:
        for name in todo:
            if asked >= QUESTIONS:
                break
            missing, readable = set(names[name]), True
            for ident, lat, lon in sorted(near[name], key=lambda n: n[0] not in places):
                state, found, held = place(stop, ident, (lat, lon), names[name])
                asked += 1 if state == "another place" else 2
                seen[state] += 1
                readable &= state != "unreadable"
                missing -= held
                if found:
                    places[ident] = {**found, "at": now}
                if not missing:
                    break
            if readable:
                done[name] = now
    except stop as refusal:
        # The map asks to wait: what was read today is kept, the rest comes another day. A refusal of access is never softened.
        if refusal.status != 429 or not (seen["priced"] or seen["priced charger by charger"]):
            raise
        slowed = True
    spoken = lambda p: p["texts"] or sorted({t for _, said in p.get("chargers", ()) for t in said})
    kept = [p for p in places.values() if spoken(p)]
    report = {"register places": len(sites), "on the map": sum(1 for n in names if near.get(n)), "read": len(set(done) & set(names)), **report, "asked": asked, "asked to slow down": slowed, **seen,
              "families": dict(Counter(p["family"] for p in kept).most_common()), "wordings": len({t for p in kept for t in spoken(p)}),
              # The sentences in use, so that a new one is seen by whoever maintains their reader.
              "sentences": [f"{n} {family}: {text[:400]}" for (family, text), n in Counter((p["family"], t) for p in kept for t in spoken(p)).most_common(150)]}
    if seen["unreadable"] > .05 * max(20, sum(seen.values())) or not kept:
        raise ValueError(f"IZIVIA map incomplete: {report}")
    return {"schemaVersion": 1, "dataset": "izivia-map-france", "country": "FR", "generatedAt": now, "source": "https://fronts-map.izivia.com/", "summary": report,
            "places": sorted(places.values(), key=lambda p: (p["family"], int(p["number"]), p["name"] or "", str(p["id"]))), "mapAt": mapped, "near": near, "done": done, "ways": WAYS}, report
