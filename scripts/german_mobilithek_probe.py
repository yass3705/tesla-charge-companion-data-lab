#!/usr/bin/env python3
"""Lists the open AFIR charging offers of the German national access point and what each public file contains. Read only."""
import collections, gzip, json, sys, time, urllib.error, urllib.request
API = "https://mobilithek.info/mdp-api/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; open-data-reader/1.0)", "Accept": "*/*", "Accept-Encoding": "gzip"}


def call(url, body=None):
    request = urllib.request.Request(url, headers={**HEADERS, **({"Content-Type": "application/json"} if body else {})}, data=body and json.dumps(body).encode())
    with urllib.request.urlopen(request, timeout=120) as reply:
        raw = reply.read()
        return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw


found = {}
for text in ("AFIR-recharging-stat", "AFIR recharging", "Ladestationen AFIR"):
    for page in range(4):
        got = json.loads(call(API + f"mdp-msa-metadata/v2/offers/search?page={page}&size=100&sort=latest,desc", {"searchString": text}))["dataOffers"]
        for o in got["content"]:
            found[o["publicationId"]] = o
        if page + 1 >= got.get("totalPages", 0):
            break
        time.sleep(1)
print(len(found), "offers")
for i, o in found.items():
    print(i, "|", o["title"], "|", ((o.get("agents") or {}).get("publisher") or {}).get("name"), "|", o.get("rights", "").split("#")[-1], "|", o.get("standardLicense"), flush=True)


def walk(o, hit):
    if isinstance(o, dict):
        if "aegiElectricChargingPoint" in o:
            hit(o["aegiElectricChargingPoint"])
        for v in o.values():
            walk(v, hit)
    elif isinstance(o, list):
        for v in o:
            walk(v, hit)


def shape(o, path, seen):
    if isinstance(o, dict):
        for k, v in o.items():
            shape(v, f"{path}.{k}", seen)
    elif isinstance(o, list):
        for v in o:
            shape(v, path + "[]", seen)
    else:
        seen[path][str(o)[:30]] += 1


SKIP = {"953828817873125376", "954064102947180544", "996825300704600064", "869246425829892096", "978597062404620288", "907574882292453376", "1024264572575293440", "980809280034390016", "1000749522967314432", "1043944773714128896"}
for i, o in found.items():
    title = o["title"].lower()
    if "dyn" in title or i in SKIP or "OPEN_DATA" not in o.get("rights", "") or o["title"].startswith(("Bundes", "Geb", "AFIR-recharging-analysis")):
        continue
    try:
        raw = call(API + f"mdp-conn-server/v1/publication/{i}/file/noauth")
    except urllib.error.HTTPError as error:
        print("REFUSED", i, o["title"], error.code, error.read()[:120], flush=True)
        continue
    except Exception as error:
        print("FAILED", i, o["title"], type(error).__name__, str(error)[:120], flush=True)
        continue
    print("READ", i, o["title"], len(raw), raw[:60], flush=True)
    try:
        doc = json.loads(raw)
    except ValueError:
        print("   xml: points", raw.count(b"externalIdentifier>") // 2, "prices", raw.count(b"pricePerKWh"))
        continue
    seen, prefixes, prices, total, priced = collections.defaultdict(collections.Counter), collections.Counter(), collections.Counter(), [0], [0]

    def hit(point):
        total[0] += 1
        ids = [e.get("identifier") for e in point.get("externalIdentifier") or []]
        prefixes["".join(c for c in str(ids[0] if ids else "none").upper() if c.isalnum())[:5]] += 1
        rates = point.get("electricEnergy") or []
        body = json.dumps(rates)
        priced[0] += "pricePerKWh" in body
        shape(point, "", seen)
    walk(doc, hit)
    print("   points", total[0], "with a kWh price", priced[0], dict(prefixes.most_common(14)))
    if total[0] > 40:
        for path, values in seen.items():
            if any(w in path.lower() for w in ("price", "rate", "tax", "payment", "applic")) and "authent" not in path.lower():
                print("     ", path, dict(values.most_common(7)))
    time.sleep(.5)
