#!/usr/bin/env python3
"""Prices of Go Electric Stations (Italy) at exact charging points, read on the operator's public station service.

The charging points and their position come from the published TCC inventory. A price is only kept for the point
whose own reference is the one of the plug: no name, address or distance ever decides alone.
"""
import argparse, collections, concurrent.futures, datetime, gzip, hashlib, json, math, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

SOURCE = "IT:go_electric_stations"
API = "https://nextcharge.app.apis.goelectricstations.com/apis"
SITE = "https://raw.githubusercontent.com/yass3705/tesla-charge-companion-production/"
APP = {"osType": "android", "appVersion": "6.2.02"}
UA = {"User-Agent": "NextCharge/6.2.02 Android", "Content-Type": "application/x-www-form-urlencoded"}
MAX_METRES, WORKERS = 100, 8
sha = lambda data: hashlib.sha256(data).hexdigest()
plain = lambda value: re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def fetch(url, form=None):
    for wait in (2, 6, None):
        try:
            request = urllib.request.Request(url, headers=UA if form else {}, data=urllib.parse.urlencode(form).encode() if form else None)
            with urllib.request.urlopen(request, timeout=40) as stream:
                return stream.read(80_000_000)
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


def points(read=fetch):
    """{exact point: position} of the operator, in the inventory now online."""
    pointer = json.loads(read(SITE + "v9-public-data/current.json"))
    raw = read(f"{SITE}{pointer['revision']}/runtime/data/v9/italy-static/all.json.gz")
    return {evse: (site[3], site[4]) for site in json.loads(gzip.decompress(raw)) if site[5].startswith("Go Electric") for g in site[8] for evse in (g[6] or [g[0]])}


def metres(a, b):
    x, y = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2)), math.radians(b[0] - a[0])
    return 6371000 * math.hypot(x, y)


def rows(body):
    doc = json.loads(body)
    if isinstance(doc, dict) and doc.get("status") == "NO_RESULTS":
        return []
    if not isinstance(doc, dict) or doc.get("status") != "OK":
        raise ValueError(f"unexpected answer: {str(doc)[:200]}")
    data = doc.get("data") or []
    if isinstance(data, dict):
        data = next((data[k] for k in ("results", "stations", "data", "connectors") if isinstance(data.get(k), list)), [])
    return [r for r in data if isinstance(r, dict)]


def shape(value):
    """Structure of a public record, with its values, short enough for a log."""
    return json.dumps(value, ensure_ascii=False)[:900]


def station(at, evses, read=fetch, trace=None):
    """{exact point: (tariff, plug)} for the points of one place."""
    near = rows(read(API + "/stationsNear", {**APP, "latitude": at[0], "longitude": at[1], "limit": 20, "favorites": 0, "tokenAppSessionForStations": ""}))
    number = lambda text: (m := re.search(r"(\d+)$", text)) and int(m.group(1))
    by_ref, by_number = {plain(e): e for e in evses}, {number(e): e for e in evses if number(e) is not None}
    found = {}
    if trace is not None:
        trace.append(f"{sorted(evses)[:3]} at {at}: {len(near)} places near, first {shape(near[:1])}")
    for site in near:
        ident = site.get("idStation") or site.get("stationId") or site.get("id")
        if ident is None or metres(at, (float(site["latitude"]), float(site["longitude"]))) > MAX_METRES:
            continue
        for plug in rows(read(API + "/stationConnectors", {**APP, "idStation": ident, "limit": 100, "offset": 0, "tokenAppSessionForStations": ""})):
            if trace is not None:
                trace.append(f"  plug {shape(plug)}")
            uid = str(plug.get("uidConnector") or "")
            evse = by_ref.get(plain(plug.get("physicalReference"))) or (by_number.get(int(uid)) if uid.isdigit() else None)
            if evse:
                found.setdefault(evse, []).append(plug.get("tariff"))
    # Several plugs on one point must share one tariff.
    return {evse: t[0] for evse, t in found.items() if t[0] and all(x == t[0] for x in t)}


def collect(out, now, read=fetch):
    places = collections.defaultdict(list)
    for evse, at in points(read).items():
        places[at].append(evse)
    prices, failures = {}, collections.Counter()
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        jobs = [pool.submit(station, at, evses, read) for at, evses in places.items()]
        for job in concurrent.futures.as_completed(jobs):
            try:
                prices.update(job.result())
            except (OSError, ValueError, KeyError, TypeError) as error:
                failures[f"{type(error).__name__}: {error}"[:160]] += 1
    total = sum(map(len, places.values()))
    if len(prices) < total * .6 or sum(failures.values()) > len(places) * .1:
        for at, evses in list(places.items())[::max(1, len(places) // 4)][:4]:
            trace = []
            try:
                station(at, evses, read, trace)
            except (OSError, ValueError, KeyError, TypeError) as error:
                trace.append(f"  {type(error).__name__}: {error}"[:300])
            print("\n".join(trace[:6]))
        raise SystemExit(f"reading too incomplete: {len(prices)} of {total} points, failures {dict(failures.most_common(5))}")
    body = gzip.compress(json.dumps({"schemaVersion": 1, "retrievedAt": now(), "points": total, "failures": dict(failures), "prices": prices}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(), 9, mtime=0)
    digest, folder = sha(body), "objects/" + SOURCE.replace(":", "_") + "/"
    (out / (folder + digest)).mkdir(parents=True)
    (out / (folder + digest) / "prices.json.gz").write_bytes(body)
    row = {"source": SOURCE, "status": "ok", "artifact_set_sha256": digest, "artifact": folder + digest + "/prices.json.gz", "sha256": digest,
           "files": [{"path": "prices.json.gz", "bytes": len(body), "sha256": digest}]}
    (out / "manifest.json").write_text(json.dumps({"schema_version": 1, "status": "complete", "created_at": now(), "sources": [row]}, indent=1) + "\n")
    return prices, total, failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    prices, total, failures = collect(parser.parse_args().out, now)
    print(f"{len(prices)} of {total} points read, failures {dict(failures)}")
    shapes, example = collections.Counter(), {}
    for evse, tariff in sorted(prices.items()):
        key = json.dumps(tariff, ensure_ascii=False, sort_keys=True)
        shapes[key] += 1
        example.setdefault(key, evse)
    for key, count in shapes.most_common():
        print(count, example[key], key[:1500])


if __name__ == "__main__":
    main()
