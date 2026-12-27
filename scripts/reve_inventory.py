#!/usr/bin/env python3
"""Spanish national register, list of places: the documented API, five requests an hour at most.

The points of the register change code (EDP moved from ES*GFX to ES*EDP); a price can only be
attached to a point TCC knows. One pass reads the operators of FIRST, then every page. A pass is
resumed from the artifact of the previous run and never publishes anything.
"""
import argparse
import datetime as dt
import gzip
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

BASE = "https://www.mapareve.es/api/external/v1/locations"
REPO = "yass3705/tesla-charge-companion-data-lab"
NAME = "tcc-reve-inventory"
HOURLY = 5
FIRST = ("EDP",)
AGAIN = dt.timedelta(days=3)


def stamp(now):
    return now.isoformat(timespec="seconds").replace("+00:00", "Z")


def hour(text):
    return text[:13]


def start(now):
    return {"schemaVersion": 1, "startedAt": stamp(now), "finishedAt": None, "queue": [*FIRST, None], "page": 1,
            "pages": None, "read": [], "requests": [], "stop": None}


def advance(state, places, fetch, now):
    """Reads what this hour still allows. A refusal ends the run; what was read stays."""
    if state["finishedAt"]:
        return
    state["requests"] = [t for t in state["requests"] if hour(t) == hour(stamp(now()))]
    state["stop"] = None
    while state["queue"] and len(state["requests"]) < HOURLY:
        party = state["queue"][0]
        state["requests"].append(stamp(now()))
        status, total, rows = fetch(party, state["page"])
        if status != 200 or not isinstance(rows, list) or not isinstance(total, int):
            state["stop"] = f"HTTP {status}"
            return
        for row in rows:
            places[row["id"]] = row
        state["pages"] = total
        state["read"].append([party, state["page"], len(rows)])
        if state["page"] < total:
            state["page"] += 1
            continue
        state["queue"].pop(0)
        state.update(page=1, pages=None)
    if not state["queue"]:
        state["finishedAt"] = stamp(now())


def fetch(party, page):
    query = {"page": page, "limit": 100, **({"party_id": party} if party else {})}
    request = urllib.request.Request(BASE + "?" + urllib.parse.urlencode(query),
                                     headers={"x-api-key": os.environ["REVE_API_KEY"], "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=120) as answer:
            total = answer.headers.get("total-pages", "")
            body = json.loads(answer.read())
            rows = body if isinstance(body, list) else body.get("data")
            return answer.status, int(total) if total.isdigit() else None, rows
    except urllib.error.HTTPError as error:
        return error.code, None, None
    except (OSError, ValueError) as error:
        return type(error).__name__, None, None


def previous():
    listed = json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/actions/artifacts?name={NAME}&per_page=20"]))["artifacts"]
    listed = [a for a in listed if not a["expired"] and a["workflow_run"]["head_branch"] == "main"]
    if not listed:
        return None, {}
    last = max(listed, key=lambda a: a["id"])
    archive = zipfile.ZipFile(io.BytesIO(subprocess.check_output(["gh", "api", f"repos/{REPO}/actions/artifacts/{last['id']}/zip"])))
    return json.loads(archive.read("state.json")), json.loads(gzip.decompress(archive.read("places.json.gz")))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    now = lambda: dt.datetime.now(dt.timezone.utc)
    state, places = previous()
    if state and state["finishedAt"] and now() - dt.datetime.fromisoformat(state["startedAt"].replace("Z", "+00:00")) >= AGAIN:
        state = None
    if not state:
        state, places = start(now()), {}
    elif state["finishedAt"]:
        print("the last pass is recent enough")
        return 0
    before = len(places)
    advance(state, places, fetch, now)
    out.mkdir(parents=True)
    (out / "state.json").write_text(json.dumps(state, ensure_ascii=False))
    (out / "places.json.gz").write_bytes(gzip.compress(json.dumps(places, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0))
    print(json.dumps({**{k: state[k] for k in ("startedAt", "finishedAt", "queue", "page", "pages", "stop")},
                      "requests": len(state["requests"]), "places": len(places), "new": len(places) - before}))
    if places and before == 0:
        print("sample", json.dumps(next(iter(places.values())), ensure_ascii=False)[:2500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
