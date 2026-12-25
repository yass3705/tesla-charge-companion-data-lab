#!/usr/bin/env python3
"""Swiss national charging data (SFOE, ich-tanke-strom.ch): locations and operator tariffs, OCPI 2.3.

Replaces the OICP download that data.geo.admin.ch removed with its release of 16 December 2026.
Public read-only API without authentication; the source must be named. An incomplete reading is refused.
https://github.com/SFOE/ichtankestrom_Documentation/blob/main/How%20to%20query%20ich%20tanke%20strom.md
"""
import argparse, datetime, gzip, hashlib, json, time, urllib.error, urllib.request
from pathlib import Path

SOURCE = "CH:national_ocpi"
BASE = "https://api.emobility-prod.prometheon.bfe.admin.ch/ocpi/"
HEADERS = {"Accept": "application/json", "Accept-Encoding": "gzip", "User-Agent": "open-data-reader/1.0"}
LIMIT, PAGES, MINIMUM = 1000, 400, {"locations": 4000, "tariffs": 1}
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def fetch(url):
    """One page. A refusal (403 is also the documented rate limit) ends the reading; only an outage is tried again."""
    for wait in (5, 30, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=90) as reply:
                raw = reply.read()
                if reply.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw), int(reply.headers["X-Total-Count"])
        except urllib.error.HTTPError as error:
            if error.code < 500 or wait is None:
                raise
        except OSError:
            if wait is None:
                raise
        time.sleep(wait)


def identity(item):
    key = tuple(item.get(k) for k in ("country_code", "party_id", "id"))
    if not all(isinstance(k, str) and k for k in key):
        raise ValueError("object without operator identity")
    return key


def read_all(module, read=fetch):
    """Every object of a module; pages may be short, so the position follows what was really returned."""
    items, offset = {}, 0
    for _ in range(PAGES):
        page, total = read(f"{BASE}{module}?limit={LIMIT}&offset={offset}")
        if page.get("status_code") != 1000 or not isinstance(page.get("data"), list):
            raise ValueError(f"{module}: OCPI status {page.get('status_code')}")
        rows = page["data"]
        items.update((identity(row), row) for row in rows)
        offset += len(rows)
        if offset >= total:
            break
        if not rows:
            raise ValueError(f"{module}: empty page at {offset} of {total}")
    else:
        raise ValueError(f"{module}: too many pages")
    if len(items) < MINIMUM[module]:
        raise ValueError(f"{module}: only {len(items)} objects")
    return [items[key] for key in sorted(items)], total


def collect(out, now, read=fetch):
    started = now()
    data, totals = {}, {}
    for module in ("locations", "tariffs"):
        data[module], totals[module] = read_all(module, read)
    rows = [row for row in data["locations"] if row.get("publish") is not False]
    evses = [e for row in rows for e in row.get("evses") or [] if e.get("status") != "REMOVED"]
    known = {identity(t) for t in data["tariffs"]}
    links = [(row["country_code"], row["party_id"], t) for row in rows for e in row.get("evses") or []
             for c in e.get("connectors") or [] for t in c.get("tariff_ids") or []]
    summary = {"locations": len(rows), "evses": len(evses), "tariffs": len(data["tariffs"]), "announced": totals,
               "tariffLinks": len(links), "tariffLinksResolved": sum(link in known for link in links)}
    body = json.dumps({"schemaVersion": 1, "source": BASE, "attribution": "Swiss Federal Office of Energy SFOE, ich-tanke-strom.ch",
                       "startedAt": started, "retrievedAt": now(), "summary": summary, "locations": rows, "tariffs": data["tariffs"]},
                      ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    packed = gzip.compress(body, 9, mtime=0)
    digest, folder = sha(packed), "objects/" + SOURCE.replace(":", "_") + "/"
    target = out / (folder + digest)
    target.mkdir(parents=True)
    (target / "national.json.gz").write_bytes(packed)
    row = {"source": SOURCE, "status": "ok", "artifact_set_sha256": digest, "artifact": f"{folder}{digest}/national.json.gz", "sha256": digest,
           "summary": summary, "files": [{"path": "national.json.gz", "bytes": len(packed), "sha256": digest}]}
    (out / "manifest.json").write_text(json.dumps({"schema_version": 1, "status": "complete", "created_at": now(), "sources": [row]}, indent=1) + "\n")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    print(json.dumps(collect(parser.parse_args().out, now)))


if __name__ == "__main__":
    main()
