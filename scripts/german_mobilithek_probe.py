#!/usr/bin/env python3
"""Lists the open AFIR charging offers of the German national access point and what each public file contains. Read only."""
import collections, gzip, json, sys, time, urllib.error, urllib.request
API = "https://mobilithek.info/mdp-api/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; open-data-reader/1.0)", "Accept": "application/json", "Accept-Encoding": "gzip"}


def call(url, body=None):
    request = urllib.request.Request(url, headers={**HEADERS, **({"Content-Type": "application/json"} if body else {})}, data=body and json.dumps(body).encode())
    with urllib.request.urlopen(request, timeout=240) as reply:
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


def shape(value, path, seen, depth=0):
    if isinstance(value, dict):
        for k, v in value.items():
            shape(v, f"{path}.{k}", seen, depth + 1)
    elif isinstance(value, list):
        for v in value[:40]:
            shape(v, path + "[]", seen, depth + 1)
    else:
        seen[path].add(str(value)[:40])


for i, o in found.items():
    title = o["title"].lower()
    if "stat" not in title or "dyn" in title or "afir" not in title:
        continue
    try:
        detail = json.loads(call(API + "mdp-msa-metadata/v2/offers/" + i))
        contract = detail["contractOffer"]
        head = [contract.get("providerApprovalRequired"), contract.get("providerApprovalAnonymousAccessRequired"), detail["accessRights"].split("/")[-1]]
        raw = call(API + f"mdp-conn-server/v1/publication/{i}/file/noauth")
        text = raw.decode("utf-8", "replace")
        print("READ", i, o["title"], *head, len(raw), "points", text.count('"aegiRefillPoint') or text.count("RefillPoint"), "kWh prices", text.count("pricePerKWh"), text[:80].replace("\n", " "), flush=True)
        if len(sys.argv) > 1 and i == sys.argv[1]:
            seen = collections.defaultdict(set)
            shape(json.loads(text), "", seen)
            for p, v in seen.items():
                print("  ", p, sorted(v)[:4])
    except urllib.error.HTTPError as error:
        print("REFUSED", i, o["title"], *head, error.code, flush=True)
    except Exception as error:
        print("FAILED", i, o["title"], type(error).__name__, str(error)[:120], flush=True)
    time.sleep(1)
