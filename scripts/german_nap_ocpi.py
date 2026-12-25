#!/usr/bin/env python3
"""German charging points and ad hoc prices the operators publish under AFIR, from the open MobiData BW database (OCPI 3.0).

MobiData BW republishes the national access point (Mobilithek) feeds every day, without authentication. Only feeds with an
open licence are read, each with its attribution; Tesla and the federal register have their own collection. The open feeds
it leaves out are read from the access point itself (german_mobilithek_feeds).
https://mobidata-bw.de  https://github.com/binary-butterfly/ocpdb
"""
import argparse, collections, datetime, gzip, json, sys, time, urllib.error, urllib.request
from pathlib import Path
from german_mobilithek_feeds import read_feeds
from swiss_nap_ocpi import HEADERS, sha

SOURCE = "DE:national_ocpi"
SITE = "https://api.mobidata-bw.de/ocpdb/api/public/"
LICENCES = {"cc-zero", "cc-by/4.0"}
EXCLUDED = {"datex2_tesla"}
LIMIT, PAGES, MINIMUM = 1000, 200, 20000


def fetch(url, sleep=time.sleep):
    """One page. The service limits bulk pages, for everyone together, and asks to come back later: its 429 is waited out,
    longer each time and for three quarters of an hour at most. An outage is tried again; any other refusal ends the reading."""
    outages = refusals = 0
    while True:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=180) as reply:
                raw = reply.read()
                return json.loads(gzip.decompress(raw) if reply.headers.get("Content-Encoding") == "gzip" else raw)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                refusals += 1
                asked = error.headers.get("Retry-After") or ""
                wait = max(min(90 * refusals, 600), int(asked) if asked.isdigit() else 0)
                said = " ".join((error.read(300) if error.fp else b"").decode("utf-8", "replace").split())
                print(f"429, Retry-After {asked or 'absent'}: waiting {wait} s {said if refusals == 1 else ''}", file=sys.stderr, flush=True)
                if refusals > 8 or wait > 900:
                    raise
            elif error.code >= 500 and outages < 3:
                outages += 1
                wait = 20 * outages
            else:
                raise
        except OSError:
            outages += 1
            wait = 20 * outages
            if outages > 3:
                raise
        sleep(wait)


def read_all(module, uid, read=fetch, pause=time.sleep):
    items, offset = {}, 0
    for _ in range(PAGES):
        page = read(f"{SITE}ocpi/3.0/{module}?source_uid={uid}&sorted_by=id&limit={LIMIT}&offset={offset}")
        rows = page["items"]
        for row in rows:
            if row.get("source") != uid or not isinstance(row.get("id"), str):
                raise ValueError(f"{module}: row outside {uid}")
            items[row["id"]] = row
        offset += len(rows)
        if offset >= page["total_count"]:
            break
        if not rows:
            raise ValueError(f"{module}: empty page at {offset} of {page['total_count']}")
        pause(6)
    else:
        raise ValueError(f"{module}: too many pages")
    # Points come and go while a large feed is read; a real gap is refused.
    if len(items) < .995 * offset:
        raise ValueError(f"{module}: {len(items)} objects for {offset} rows")
    return [items[key] for key in sorted(items)]


def slim(place):
    """What a price needs: identity, place, connectors, and the last published state of each point with its date."""
    kept = {k: place.get(k) for k in ("original_id", "name", "address", "postal_code", "city", "coordinates") if place.get(k)}
    kept["coordinates"] = [place["coordinates"]["latitude"], place["coordinates"]["longitude"]]
    kept["operator"] = {k: v for k, v in (place.get("operator") or {}).items() if k in ("name", "emobility_uid") and v}
    if (place.get("owner") or {}).get("name"):
        kept["owner"] = place["owner"]["name"]
    if (place.get("opening_times") or {}).get("twentyfourseven"):
        kept["always"] = True
    kept["evses"] = [{"id": e["evse_id"], **{name: e[key] for name, key in (("state", "status"), ("stateAt", "status_last_updated")) if e.get(key)}, "connectors": [{"standard": c.get("standard"), "type": c.get("power_type"), "power": c.get("max_electric_power")}
                                                        for c in e.get("connectors") or []]}
                     for pool in place.get("charging_pool") or [] for e in pool.get("evses") or [] if e.get("evse_id") and e.get("status") not in ("REMOVED", "PLANNED")]
    return kept


def assigned(rows, places, tariffs):
    """Which published tariff applies to which charging point, for whom and since when."""
    points = {e.get("uid"): e.get("evse_id") for p in places for pool in p.get("charging_pool") or [] for e in pool.get("evses") or []}
    names = {t["id"]: t["original_id"] for t in tariffs}
    links = []
    for row in rows:
        if row.get("connectors"):
            raise ValueError("tariff assigned to single connectors: not read yet")
        evses = sorted({points[e["evse_uid"]] for e in row.get("evses") or [] if points.get(e["evse_uid"])})
        if evses and row["tariff_id"] in names:
            links.append({"tariff": names[row["tariff_id"]], "evses": evses, **{k: row[k] for k in ("audience", "start_date_time", "end_date_time") if row.get(k)}})
    return links


def describe(feed, audiences):
    places, evses = feed["locations"], [e for p in feed["locations"] for e in p["evses"]]
    return {"locations": len(places), "evses": len(evses), "states": dict(collections.Counter(e.get("state", "ABSENT") for e in evses)), "tariffs": len(feed["tariffs"]),
            "evsesWithTariff": len({e for l in feed["links"] for e in l["evses"]}), "audiences": audiences, "operators": len({p["operator"].get("name") for p in places})}


def kept(folder, at):
    """Feeds an interrupted reading finished less than eight hours ago: not asked for again."""
    found = {}
    for path in sorted(folder.glob("*.json.gz")) if folder else ():
        part = json.loads(gzip.decompress(path.read_bytes()))
        age = datetime.datetime.fromisoformat(at.replace("Z", "+00:00")) - datetime.datetime.fromisoformat(part["readAt"].replace("Z", "+00:00"))
        if datetime.timedelta(0) <= age < datetime.timedelta(hours=8):
            found[part["uid"]] = part
    return found


def collect(out, now, read=fetch, pause=time.sleep, direct=read_feeds, parts=None, earlier=None):
    started = now()
    earlier = kept(earlier, started)
    feeds, summary = {}, {}
    # The short part first: a refusal is known at once.
    opened = direct(datetime.datetime.fromisoformat(started.replace("Z", "+00:00")))
    for feed in read(SITE + "v1/sources")["items"]:
        uid = feed["uid"]
        if not uid.startswith("datex2_") or uid in EXCLUDED or feed.get("attribution_license") not in LICENCES or feed.get("static_status") != "ACTIVE":
            continue
        part = earlier.get(uid)
        if part and part["feed"]["updatedAt"] == feed["static_data_updated_at"]:
            feeds[uid], summary[uid], started = part["feed"], part["summary"], min(started, part["readAt"])
            print(uid, "read at", part["readAt"], "by the interrupted reading", file=sys.stderr, flush=True)
            continue
        since = now()
        found = [p for p in read_all("locations", uid, read, pause) if p.get("publish") is not False and p.get("coordinates")]
        places = [p for p in map(slim, found) if p["evses"]]
        published = read_all("tariffs", uid, read, pause)
        links = assigned(read_all("tariff-associations", uid, read, pause), found, published)
        tariffs = {t["original_id"]: {k: t.get(k) for k in ("currency", "type", "tax_included", "elements", "last_updated", "min_price", "max_price", "start_date_time", "end_date_time") if t.get(k) is not None} for t in published}
        feeds[uid] = {"name": feed["name"], "offer": feed["public_url"], "licence": feed["attribution_license"], "attribution": feed.get("attribution_contributor"),
                      "updatedAt": feed["static_data_updated_at"], "locations": places, "tariffs": tariffs, "links": links}
        summary[uid] = describe(feeds[uid], sorted({l.get("audience", "") for l in links}))
        print(uid, summary[uid], now(), file=sys.stderr, flush=True)
        if parts:
            parts.mkdir(parents=True, exist_ok=True)
            (parts / f"{uid}.json.gz").write_bytes(gzip.compress(json.dumps({"uid": uid, "readAt": since, "feed": feeds[uid], "summary": summary[uid]}).encode(), 6, mtime=0))
    if sum(s["locations"] for s in summary.values()) < MINIMUM:
        raise ValueError(f"incomplete reading: {summary}")
    for uid, feed in opened.items():
        feeds[uid], summary[uid] = feed, describe(feed, ["AD_HOC_PAYMENT"])
        paid = {e for l in feed["links"] for e in l["evses"]}
        largest = collections.Counter((p["operator"]["name"], e["id"] in paid) for p in feed["locations"] for e in p["evses"])
        print(uid, summary[uid], feed["unread"], "largest operators, with a price or not:", largest.most_common(60), now(), file=sys.stderr, flush=True)
    body = json.dumps({"schemaVersion": 1, "source": SITE, "attribution": "MobiData BW, Mobilithek and the operators named in each feed", "startedAt": started, "retrievedAt": now(),
                       "summary": summary, "feeds": feeds}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    packed = gzip.compress(body, 9, mtime=0)
    digest, folder = sha(packed), "objects/" + SOURCE.replace(":", "_") + "/"
    target = out / (folder + digest)
    target.mkdir(parents=True)
    (target / "national.json.gz").write_bytes(packed)
    row = {"source": SOURCE, "status": "ok", "artifact_set_sha256": digest, "artifact": f"{folder}{digest}/national.json.gz", "sha256": digest,
           "summary": summary, "files": [{"path": "national.json.gz", "bytes": len(packed), "sha256": digest}]}
    (out / "manifest.json").write_text(json.dumps({"schema_version": 1, "status": "complete", "created_at": now(), "sources": [row]}, indent=1) + "\n")
    return {**summary, "bytes": len(packed)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--parts", type=Path, help="keeps each feed as soon as it is read")
    parser.add_argument("--earlier", type=Path, help="parts of an interrupted reading")
    args = parser.parse_args()
    now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    print(json.dumps(collect(args.out, now, parts=args.parts, earlier=args.earlier), indent=1))


if __name__ == "__main__":
    main()
