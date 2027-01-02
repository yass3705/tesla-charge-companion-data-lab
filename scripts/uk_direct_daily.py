#!/usr/bin/env python3
"""Regular reading of the British operators that publish their own prices: Be.EV, Applegreen, Wenea, Zest and GeniePoint.

Public maps and open data of each operator, without account: one pass, serial calls, and a refusal ends the operator's reading.
A file is kept only when the compiler of the site itself (--site, folder scripts of Production) accepts it with nearly as many
priced plugs as the last file: this is the count that is compared. Otherwise the last file stays.
"""
import argparse, collections, gzip, html, http.cookiejar, io, json, re, sys, time, urllib.error, urllib.parse, urllib.request, zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = "TeslaChargeCompanionDataLab/1.0 (+public read-only inventory)"
KEEP = 0.8  # below this share of the last file, the answer is not believed
LIMIT = 40_000_000
WENEA_RATES = "https://wenea.com/uk/charging-tariffs/"


class Unusable(Exception):
    pass


class Web:
    """One session. Nothing is asked again after a refusal."""
    def __init__(self):
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def get(self, url, body=None, headers=None):
        request = urllib.request.Request(url, data=body, headers={"User-Agent": AGENT, "Accept": "application/json,*/*", **(headers or {})})
        try:
            with self.opener.open(request, timeout=90) as answer:
                data = answer.read(LIMIT + 1)
        except urllib.error.HTTPError as error:
            raise Unusable(f"{urllib.parse.urlsplit(url).netloc} answered {error.code}") from None
        except OSError as error:
            raise Unusable(f"no answer: {type(error).__name__}") from None
        if len(data) > LIMIT:
            raise Unusable("answer too large")
        return data

    def json(self, url, **more):
        try:
            return json.loads(self.get(url, **more))
        except ValueError:
            raise Unusable("not JSON") from None


def only(row, *keys):
    return {key: row.get(key) for key in keys}


def beev(web):
    rows = web.json("https://be-ev.co.uk/api/sites/GetMarkersWithFilters?" + "&".join([
        "Availability=o:0,a:0", "ChargerType=f:0,r:0,ur:0", "ConnectorType=type2:0,ccs:0,chademo:0",
        "Facilities=RESTAURANT:0,PARKING_LOT:0,SPORT:0,CAFE:0,HOTEL:0,MALL:0,SUPERMARKET:0,TRAIN_STATION:0,RECREATION_AREA:0,NATURE:0", "source=fuuse"]))
    sites = [only(site, "siteId", "name", "formattedAddress", "coordinates", "isBeevOperated", "openingTimes") | {"chargePoints": [
        only(point, "chargePointId", "tariff") | {"connectors": [only(c, "connectorId", "plugType", "powerOutput", "physicalReference") for c in point["connectors"]]}
        for point in site["chargePoints"]]} for site in rows if site.get("isBeevOperated") is True]
    return {"country": "GB", "network": "Be.EV", "source": "official Be.EV public website map API", "sites": sorted(sites, key=lambda s: str(s["siteId"]))}


def zest(web):
    source = "https://map.zest.uk.com/MapData.json"
    locations = [only(place, "id", "name", "geoPosition", "postCode", "public") | {"chargePoints": [{"evses": [
        only(e, "id", "currentType", "maxPower", "status", "pricePerKwh", "dayPricePerKwh", "nightPricePerKwh", "idleFeePerMinute", "dayIdleFeePerMinute", "nightIdleFeePerMinute")
        | {"connectors": [only(c, "type", "format") for c in e["connectors"]]} for e in point["evses"]]} for point in place["chargePoints"]]}
        for place in web.json(source)["locations"] if place.get("public") is True]
    return {"country": "GB", "network": "Zest", "source": source, "data": {"locations": sorted(locations, key=lambda p: str(p["id"]))}}


def geniepoint(web):
    base = "https://opendata.geniepoint.co.uk/"
    def rows(name):
        answer = web.json(base + name)
        if answer.get("status_code") not in (None, 1000) or not isinstance(answer.get("data"), list):
            raise Unusable(name + " is not a successful list")
        return answer["data"]
    locations = [only(place, "country_code", "party_id", "id", "publish", "name", "address", "city", "postal_code", "country", "coordinates") | {"evses": [
        only(e, "uid", "evse_id", "status") | {"connectors": [only(c, "id", "standard", "power_type", "max_electric_power", "tariff_ids") for c in e.get("connectors") or []]}
        for e in place.get("evses") or []]} for place in rows("locations")]
    time.sleep(1)
    tariffs = [only(t, "id", "currency", "type") | {"elements": [{"price_components": [only(c, "type", "price", "vat", "step_size") for c in e.get("price_components") or []],
               "restrictions": e.get("restrictions")} for e in t.get("elements") or []]} for t in rows("tariffs")]
    return {"country": "GB", "network": "GeniePoint", "sourceLocations": base + "locations", "sourceTariffs": base + "tariffs", "locations": locations, "tariffs": tariffs}


def wenea_rates(page):
    """[(kind, from kW, to kW, pounds a kWh)] of the three classes that the tariff page announces."""
    text = " ".join(html.unescape(re.sub(r"<(script|style)\b.*?</\1>|<[^>]*>", " ", page, flags=re.S | re.I)).split())
    title = r"\b(AC|DC|HPC)\s*·\s*([\d.,]+)\s*kW\s*[–-]\s*([\d.,]+)\s*kW"
    found = set()
    for block in re.finditer(title + rf"((?:(?!{title}).)*?)£\s*(\d+\.\d+)\s*/\s*kWh", text):
        found.add((block[1], float(block[2].replace(",", ".")), float(block[3].replace(",", ".")), float(block[len(block.groups())])))
    if sorted(f[0] for f in found) != ["AC", "DC", "HPC"] or any(not .2 <= f[3] <= 2 for f in found):
        raise Unusable(f"the tariff page is not understood: {sorted(found)}")
    return sorted(found)


def wenea_price(rates, standard, kw):
    """The class by plug and power. A direct current plug above the last power of a class belongs to the next one."""
    direct = standard != "IEC_62196_T2"
    classes = [r for r in sorted(rates, key=lambda r: r[2]) if (r[0] != "AC") == direct]
    fits = next((r for r in classes if kw <= r[2]), None)
    return fits if fits and kw >= min(r[1] for r in classes) else None


def wenea(web):
    rates = wenea_rates(web.get(WENEA_RATES, headers={"Accept": "text/html"}).decode("utf-8", "replace"))
    source = "https://wenea.com/apilocation/data.zip"
    try:
        with zipfile.ZipFile(io.BytesIO(web.get(source))) as z:
            places = json.loads(z.read("locations.json").decode("utf-8-sig"))
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise Unusable("the open data file is not readable") from None
    locations = []
    for place in places:
        if str(place.get("country") or "").upper() not in ("GB", "GBR", "UNITED KINGDOM"):
            continue
        # The page gives these prices for the stations that Wenea owns; a partner sets its own.
        if any((place.get(role) or {}).get("name") != "Wenea Mobile Energy" for role in ("owner", "operator")):
            continue
        evses = []
        for e in place.get("evses") or []:
            plugs = []
            for c in e.get("connectors") or []:
                rate = wenea_price(rates, c.get("standard"), float(c.get("max_electric_power") or 0) / 1000)
                if rate is None:
                    raise Unusable(f"plug outside the announced classes: {c.get('standard')} {c.get('max_electric_power')}")
                plugs.append(only(c, "id", "standard", "format", "power_type", "max_electric_power") | {"tcc_direct_price": {"currency": "GBP", "unit": "kWh", "amount": rate[3], "powerBand": rate[0], "source": WENEA_RATES}})
            evses.append(only(e, "uid", "evse_id", "status", "physical_reference") | {"connectors": plugs})
        locations.append(only(place, "id", "name", "address", "city", "postal_code", "country", "coordinates", "owner", "operator", "opening_times") | {"evses": evses})
    for place in locations:
        for role in ("owner", "operator"):
            place[role] = {"name": place[role]["name"]}
    return {"country": "GB", "network": "Wenea", "sourceZip": source, "officialTariffPage": WENEA_RATES,
            "pricingProfiles": [{"kind": k, "minKw": a, "maxKw": b, "pricePerKwhGbp": p} for k, a, b, p in rates], "locations": locations}


def applegreen(web, wait=.5):
    base = "https://driver.applegreenelectric.com"
    page = web.get(base + "/findCharger", headers={"Accept": "text/html"}).decode("utf-8", "replace")
    # The page hands every visitor a form token that its own map sends back.
    token = dict(re.findall(r'<meta[^>]+name=["\'](_csrf_header|_csrf)["\'][^>]+content=["\']([^"\']+)', page, re.I))
    asked = {"X-JSON-TYPES": "None", "X-APP-TYPE": "WEB", "X-Requested-With": "XMLHttpRequest", "Referer": base + "/findCharger",
             **({token["_csrf_header"]: token["_csrf"]} if len(token) == 2 else {})}
    bounds = {"northEastLat": 61.2, "northEastLng": 2.5, "southWestLat": 49.5, "southWestLng": -8.8}
    seen = web.json(base + "/stationFacade/findStationsInBounds", body=json.dumps({"filterByIsManaged": True, "filterByBounds": bounds}).encode(),
                    headers={**asked, "Content-Type": "application/json"}).get("data")
    if not seen:
        raise Unusable("empty map")
    stations = []
    for row in seen:
        time.sleep(wait)
        found = web.json(base + "/stationFacade/findStationById?" + urllib.parse.urlencode({"stationId": row["id"]}), headers=asked)
        station = found.get("data") if found.get("success") else None
        if not station:
            raise Unusable("a station of the map has no detail")
        if station.get("addressCountryIso2Code") != "GB" or station.get("deleted") or station.get("stationAccessLevelId") != "PUBLIC":
            continue
        stations.append(only(station, "id", "deleted", "stationAccessLevelId", "caption", "siteDisplayName", "addressAddress1", "addressCity", "addressZipCode", "latitude", "longitude")
            | {"stationSockets": [only(s, "id", "socketStatusId", "maximumPower", "stationModelSocketSocketTypeId", "stationModelSocketVoltageType")
               | {"socketPrices": [only(p, "deleted", "billingPlanCode", "currency", "kwhPrice", "transactionFee") for p in s.get("socketPrices") or [] if p.get("billingPlanCode") == "Guest_Plan"]}
               for s in station.get("stationSockets") or []]})
    return {"country": "GB", "network": "Applegreen Electric", "source": base + "/findCharger", "stations": sorted(stations, key=lambda s: s["id"])}


OPERATORS = {"Be.EV": (beev, "uk_beev_public_map.json.gz", "beev"), "Zest": (zest, "uk_zest_public_map.json.gz", "zest"),
             "GeniePoint": (geniepoint, "uk_geniepoint_official_ocpi.json.gz", "geniepoint"), "Wenea": (wenea, "uk_wenea_direct_priced.json.gz", "wenea"),
             "Applegreen": (applegreen, "uk_applegreen_public_stations.json.gz", "applegreen")}


def prices(compiled):
    """Prices per kWh of the plugs that the site would show, with their number."""
    return collections.Counter(t["elements"][0]["price_components"][0]["price"] for t in compiled["tariffs"])


def run(out, site, operators=OPERATORS, root=ROOT, web=Web):
    lines, failed = [], []
    for name, (read, filename, compiler) in operators.items():
        last = (Path(root) / "data/national" / filename).read_bytes()
        before = prices(getattr(site, compiler)(json.loads(gzip.decompress(last)), filename, last))
        try:
            found = read(web()) | {"retrievedAt": datetime.now(timezone.utc).isoformat()}
            blob = gzip.compress(json.dumps(found, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)
            after = prices(getattr(site, compiler)(found, filename, blob))
            if sum(after.values()) < KEEP * sum(before.values()):
                raise Unusable(f"{sum(after.values())} priced plugs instead of {sum(before.values())}")
        except (Unusable, AssertionError, KeyError, TypeError, ValueError, AttributeError) as error:
            failed.append(name)
            lines.append(f"{name}: last file kept ({str(error)[:200] if isinstance(error, (Unusable, AssertionError)) else type(error).__name__})")
            continue
        path = Path(out) / "data/national" / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        changed = {p: after[p] - before[p] for p in sorted({*after, *before}) if after[p] != before[p]}
        lines.append(f"{name}: {sum(after.values())} priced plugs (before: {sum(before.values())}), {len(blob)} bytes; prices that moved: {changed or 'none'}")
    return lines, failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="folder that receives the files, under the same paths as the repository")
    parser.add_argument("--site", required=True, help="folder scripts of Production")
    given = parser.parse_args()
    sys.path.insert(0, given.site)
    import compile_uk_direct_batch
    told, bad = run(given.out, compile_uk_direct_batch)
    print("\n".join(told))
    for name in bad:
        print(f"::warning::British operators, {name}: to look at")
    sys.exit(1 if bad else 0)
