"""Prices shown station by station on IZIVIA's public map, for the networks it runs (Q-Park, IKEA, Système U, Limoges…).

Read once a week, at the pace already used for IZIVIA FAST. The text of the operator is kept word for word: its meaning is
settled by the reader. Only stations of the national register are asked for, and no account is used.
"""
import math, re, threading, urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from izivia_fast_probe import request

# Families of register codes: FR OTH E OTHR…, FR QPK E QPRK… Company car parks (IZIG) and the networks already read elsewhere are left out.
FAMILIES = {"OTHR", "QPRK", "IKEA", "OAZS", "IZIM", "FRAI", "SENT", "LIMO", "UNIB", "AUCH", "IMAX", "LVPR", "LFRE"}
FILTERS = {"chargingConnectors": [], "supportsAutocharge": False, "onlyTwentyFourSeven": False, "onlyAvailable": False, "capabilityTypes": [], "marketingNetworkIds": []}
CODE = re.compile(r"FR[A-Z0-9]{3}E(" + "|".join(sorted(FAMILIES)) + r")\d+")
NEAR = 150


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


def texts(items):
    """Words of the price of the place itself, never of a subscription."""
    out = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and item.get("itemType") == "charging_location":
            for value in item.get("rawPricingInfos") or item.get("pricingInfos") or []:
                value = " ".join(str(value).split())
                if value and value not in out:
                    out.append(value)
    return out


def place(stop, ident, spot):
    status, detail = ask(stop, f"charging-locations/{ident}", "POST", {"filters": FILTERS})
    if status != 200 or not isinstance(detail, dict):
        return "unreadable", None
    legacy = str(detail.get("legacyId") or "").split("*")
    if len(legacy) < 5 or legacy[3] not in FAMILIES or not legacy[4].isdigit():
        return "another network", None
    query = {k: v for k, v in (("legacyId", detail.get("legacyId")), ("stationEmipId", detail.get("firstStationEmipId"))) if v}
    status, items = ask(stop, f"charging-locations/{ident}/pricing-info-items?" + urllib.parse.urlencode(query))
    if status != 200:
        return "unreadable", None
    found = texts(items)
    return "priced" if found else "without a price", {"family": legacy[3], "number": legacy[4], "name": detail.get("name"), "lat": spot[0], "lon": spot[1], "texts": found}


def collect(stop, iso, rows, spot, key):
    sites, cells = defaultdict(int), defaultdict(list)
    for row in rows:
        if CODE.fullmatch(key(row.get("id_pdc_itinerance"))):
            try:
                sites[spot(row)] += 1
            except (ValueError, KeyError, TypeError):
                continue
    if not 1000 <= len(sites) <= 9000:
        raise ValueError(f"IZIVIA register scope: {len(sites)} places")
    for lat, lon in sites:
        cells[round(lat, 2), round(lon, 2)].append((lat, lon))
    found, largest, squares = markers(stop)
    around = lambda at: any(metres(*at, *site) <= NEAR for i in (-1, 0, 1) for j in (-1, 0, 1) for site in cells.get((round(at[0] + i / 100, 2), round(at[1] + j / 100, 2)), ()))
    wanted = sorted(i for i, at in found.items() if around(at))
    refused = threading.Event()

    def one(ident):
        if refused.is_set():
            return "stopped", None
        try:
            return place(stop, ident, found[ident])
        except stop:
            refused.set()
            raise
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(one, wanted))
    seen = Counter(state for state, _ in done)
    places = [p for _, p in done if p]
    report = {"register places": len(sites), "map places": len(found), "largest square": largest, "squares": squares, "asked": len(wanted), **seen,
              "families": dict(Counter(p["family"] for p in places if p["texts"]).most_common()), "wordings": len({t for p in places for t in p["texts"]})}
    if seen["unreadable"] > .05 * max(1, len(wanted)) or seen["priced"] < 300:
        raise ValueError(f"IZIVIA map incomplete: {report}")
    return {"schemaVersion": 1, "dataset": "izivia-map-france", "country": "FR", "generatedAt": iso(), "source": "https://fronts-map.izivia.com/", "summary": report,
            "places": sorted(places, key=lambda p: (p["family"], int(p["number"]), p["name"] or ""))}, report
