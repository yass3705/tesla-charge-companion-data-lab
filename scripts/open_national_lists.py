#!/usr/bin/env python3
"""Charging points of the countries whose public lists follow the European format (DATEX II), read once a day and written alike.

Luxembourg (data.public.lu, without prices): the public network Chargy, a KML file, and the list of the other operators.
Portugal (national access point ev-nap.mobie.pt, free of licence and contract): the stations of every operator.
Nothing is guessed: a point without a power stays without one, hours that are not clear are left out. A short list is refused.
"""
import argparse, datetime, gzip, hashlib, io, json, re, time, urllib.error, urllib.request
import xml.etree.ElementTree as xml
from collections import Counter
from pathlib import Path

LU_FILES = "https://data.public.lu/fr/datasets/r/"  # Fixed addresses of the portal; what they lead to may change.
MOBIE = "https://ev-nap.mobie.pt/integration/nap/"
# country: (attribution, {part: (address, format, smallest number of places)})
COUNTRIES = {
    "LU": ("data.public.lu: Chargy (CC0), Eco-Movement", {"chargy": (LU_FILES + "22f9d77a-5138-4b02-b315-15f306b77034", "chargy", 400), "others": (LU_FILES + "6ef40d69-b8f5-453c-bd27-b644d0969cc6", "datex", 180)}),
    "PT": ("MOBI.E, ponto de acesso nacional", {"all": (MOBIE + "evChargingInfra", "datex", 7000)}),
}
HEADERS = {"User-Agent": "open-data-reader/1.0", "Accept": "*/*", "Accept-Encoding": "gzip"}
CAP = 600 * 1024**2
WEEK = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]
FAST = {"iec62196T2COMBO", "iec62196T1COMBO", "chademo"}
sha = lambda raw: hashlib.sha256(raw).hexdigest()
name_of = lambda tag: tag.rsplit("}", 1)[-1]


def fetch(url):
    """The whole file. Only an outage is tried again; a refusal ends the reading."""
    for wait in (10, 60, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as reply:
                raw = reply.read(CAP + 1)
                if reply.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
            if len(raw) > CAP:
                raise ValueError("file too large")
            return raw
        except urllib.error.HTTPError as error:
            if error.code < 500 or wait is None:
                raise
        except OSError:
            if wait is None:
                raise
        time.sleep(wait)


def find(node, path):
    """First element at this place, whatever the namespace."""
    for step in path.split("/"):
        node = next((c for c in node if name_of(c.tag) == step), None) if node is not None else None
    return node


def word(node, path):
    found = find(node, path)
    return " ".join((found.text or "").split()) if found is not None else ""


def kind_of(node):
    return next((v.rsplit(":", 1)[-1] for k, v in node.attrib.items() if name_of(k) == "type"), "") if node is not None else ""


def clock(value):
    found = re.match(r"([01]\d|2[0-4]):([0-5]\d)", value)
    if not found:
        raise ValueError("hour")
    return "24:00" if found[0] in ("23:59", "24:00") else found[0]


def hours(site):
    """[[day, from, to]] with Sunday 0; None when the list says nothing, or nothing clear."""
    given = find(site, "operatingHours")
    if kind_of(given) == "OpenAllHours":
        return [[day, "00:00", "24:00"] for day in range(7)]
    rows = []
    try:
        for period in given.iter() if given is not None else ():
            if name_of(period.tag) != "validPeriod":
                continue
            days = [d.text.strip().lower() for d in period.iter() if name_of(d.tag) == "applicableDay"]
            spans = [s for s in period if name_of(s.tag) == "recurringTimePeriodOfDay"]
            if not days or not spans:
                return None
            for span in spans:
                start, end = clock(word(span, "startTimeOfPeriod")), clock(word(span, "endTimeOfPeriod"))
                if end == "00:00":
                    end = "24:00"
                if start >= end:
                    return None
                rows += [[WEEK.index(day), start, end] for day in days]
    except ValueError:
        return None
    return sorted(rows) or None


def datex(raw):
    """Every place of a DATEX II list, read piece by piece: the Portuguese one is close to 200 MB."""
    for _, site in xml.iterparse(io.BytesIO(raw)):
        if name_of(site.tag) != "energyInfrastructureSite":
            continue
        address = find(site, "locationReference/_pointLocationExtension/facilityLocation/address")
        at = find(site, "locationReference/pointByCoordinates/pointCoordinates")
        lines = [word(line, "text") or word(line, "text/values/value") for line in address if name_of(line.tag) == "addressLine"] if address is not None else []
        points = []
        for point in site.iter():
            if name_of(point.tag) != "refillPoint":
                continue
            plugs = []
            for plug in point:
                if name_of(plug.tag) == "connector":
                    form, watts = word(plug, "connectorType"), float(word(plug, "maxPowerAtSocket") or 0)
                    plugs.append([form, "DC" if form in FAST or word(plug, "chargingMode").startswith("mode4") else "AC", round(watts / 1000, 2)])
            points.append({"code": word(point, "externalIdentifier"), "plugs": plugs})
        yield {"id": word(site, "externalIdentifier") or site.get("id") or "", "name": word(site, "name/values/value"), "address": ", ".join(x for x in lines if x), "postcode": word(address, "postcode") if address is not None else "",
               "city": (word(address, "city") or word(address, "city/values/value")) if address is not None else "", "lat": float(word(at, "latitude")), "lon": float(word(at, "longitude")),
               "operator": word(site, "operator/name/values/value"), "hours": hours(site), "points": points}
        site.clear()


def chargy(raw):
    """The public network of Luxembourg. Its points have a number, not an international code; the file gives no hours."""
    for place in xml.fromstring(raw).iter():
        if name_of(place.tag) != "Placemark":
            continue
        lon, lat = map(float, word(place, "Point/coordinates").split(",")[:2])
        found = re.fullmatch(r"(.*?),? (?:L ?- ?)?(\d{4}) (.+?) Luxembourg", word(place, "address"))
        points = {}
        for data in place.iter():
            if name_of(data.tag) != "Data" or data.get("name") != "chargingdevice":
                continue
            device = json.loads(word(data, "value"))
            for plug in device["connectors"]:  # A charger can be written twice in its place.
                kw = round(float(plug["maxchspeed"]), 1)
                points[f"{device['name']}-{plug['connector']}"] = [["", "DC" if kw > 50 else "AC", kw]]
        name = word(place, "name")
        yield {"id": min(points, default=""), "name": name, "address": found[1] if found else word(place, "address"), "postcode": found[2] if found else "", "city": found[3] if found else "", "lat": lat, "lon": lon,
               "operator": "Chargy", "hours": None, "points": [{"number": number, "plugs": plugs} for number, plugs in sorted(points.items())]}


FORMATS = {"datex": datex, "chargy": chargy}


def read_country(country, read=fetch):
    places = []
    for part, (url, form, least) in COUNTRIES[country][1].items():
        found = [{"part": part, **place} for place in FORMATS[form](read(url))]
        if len(found) < least:
            raise ValueError(f"{country} {part}: only {len(found)} places")
        places += found
    return places


def described(places):
    points = [p for place in places for p in place["points"]]
    codes = Counter(p["code"] for p in points if p.get("code"))
    return {"places": len(places), "points": len(points), "withoutPower": sum(not any(plug[2] for plug in p["plugs"]) for p in points), "codesTwice": sum(n > 1 for n in codes.values()),
            "withHours": sum(place["hours"] is not None for place in places), "alwaysOpen": sum(place["hours"] is not None and len(place["hours"]) == 7 and all(h[1:] == ["00:00", "24:00"] for h in place["hours"]) for place in places),
            "operators": dict(Counter(place["operator"] for place in places).most_common(25))}


def collect(country, out, now, read=fetch):
    source = f"{country}:open_national"
    places = read_country(country, read)
    summary = described(places)
    body = json.dumps({"schemaVersion": 1, "country": country, "attribution": COUNTRIES[country][0], "sources": {k: v[0] for k, v in COUNTRIES[country][1].items()}, "retrievedAt": now(), "summary": summary, "places": places},
                      ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    packed = gzip.compress(body, 9, mtime=0)
    digest, folder = sha(packed), "objects/" + source.replace(":", "_") + "/"
    target = out / (folder + digest)
    target.mkdir(parents=True)
    (target / "national.json.gz").write_bytes(packed)
    row = {"source": source, "status": "ok", "artifact_set_sha256": digest, "artifact": f"{folder}{digest}/national.json.gz", "sha256": digest,
           "summary": summary, "files": [{"path": "national.json.gz", "bytes": len(packed), "sha256": digest}]}
    (out / "manifest.json").write_text(json.dumps({"schema_version": 1, "status": "complete", "created_at": now(), "sources": [row]}, ensure_ascii=False, indent=1) + "\n")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country", choices=sorted(COUNTRIES))
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    print(json.dumps(collect(a.country, a.out, now), ensure_ascii=False))


if __name__ == "__main__":
    main()
