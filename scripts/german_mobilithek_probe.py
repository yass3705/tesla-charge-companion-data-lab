#!/usr/bin/env python3
"""Temporary: shows the distinct price patterns of the three open feeds. Read only."""
import collections, gzip, json, urllib.error, urllib.request
FILE = "https://mobilithek.info/mdp-api/mdp-conn-server/v1/publication/%s/file/noauth"


def call(i):
    request = urllib.request.Request(FILE % i, headers={"User-Agent": "Mozilla/5.0 (compatible; open-data-reader/1.0)", "Accept": "*/*", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(request, timeout=240) as reply:
        raw = reply.read()
        return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


def clean(o):
    if isinstance(o, dict):
        if set(o) == {"value"}:
            return clean(o["value"])
        return {k.replace("timeBasedApplicability", "time").replace("pricePer", "p"): clean(v) for k, v in o.items() if k not in ("idG", "versionG", "lastUpdated", "applicableCurrency", "brandsAccepted", "otherBrandsAccepted", "otherPaymentMeans", "paymentMode")}
    return [clean(v) for v in o] if isinstance(o, list) else o


def points(o, name="", site=None, station=None):
    if isinstance(o, dict):
        if "energyInfrastructureStation" in o:
            site = o
        if "refillPoint" in o:
            station = o
        if "aegiElectricChargingPoint" in o:
            yield site, station, o["aegiElectricChargingPoint"]
            return
        for v in o.values():
            yield from points(v, name, site, station)
    elif isinstance(o, list):
        for v in o:
            yield from points(v, name, site, station)


for uid, i in (("gridco", "984104561811357696"), ("eround", "961625658278940672")):
    doc = call(i)
    patterns, names, shown = collections.defaultdict(collections.Counter), collections.Counter(), 0
    for site, station, point in points(doc):
        orga = ((site.get("operator") or {}).get("afacAnOrganisation") or {}).get("name", {}).get("values", [{}])[0].get("value")
        names[orga] += 1
        patterns[json.dumps(clean(point.get("electricEnergy") or []), ensure_ascii=False, sort_keys=True)][orga] += 1
        if shown < 1:
            shown += 1
            print("SITE", json.dumps({k: v for k, v in site.items() if k != "energyInfrastructureStation"}, ensure_ascii=False)[:2500])
            print("STATION", json.dumps({k: v for k, v in station.items() if k != "refillPoint"}, ensure_ascii=False)[:1500])
            print("POINT", json.dumps(point, ensure_ascii=False)[:4000])
    print(uid, sum(names.values()), "OPERATORS", dict(names.most_common(80)))
    print(len(patterns), "patterns")
    for p, c in sorted(patterns.items(), key=lambda x: -sum(x[1].values()))[:75]:
        print("PATTERN", sum(c.values()), dict(c.most_common(3)), p[:1100])
    del doc
for uid, i in (("gridco", "984103903968534528"), ("eround", "961629419076456448")):
    try:
        body = json.dumps(call(i), ensure_ascii=False)
        print("DYN", uid, len(body), body.count("aegiElectricChargingPointStatus"), "price updates", body.count("energyRateUpdate"), body[:200])
        at = body.index("aegiElectricChargingPointStatus")
        print(body[at - 300:at + 900])
        import re
        print(collections.Counter(re.findall(r'"status": \{"value": "(\w+)"', body)))
    except (urllib.error.HTTPError, ValueError) as error:
        print("DYN", uid, repr(error))
