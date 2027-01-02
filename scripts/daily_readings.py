#!/usr/bin/env python3
"""Start each daily reading once a day, near its hour.

GitHub starts scheduled workflows about eight hours late and drops most of the frequent ones, while a workflow started by
another one begins at once. This task is woken every hour by the continuous chains; its own schedule is only the fallback.
A reading that already started since its hour, whatever its result, is left alone: a refusal is never asked again here.
Only those with `retryHours` get one second try, hours after a failure.
Uncertain history starts nothing.
"""
import argparse, json, subprocess, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = "yass3705/tesla-charge-companion-data-lab"
CONFIG = Path(__file__).resolve().parent.parent / "config/daily_readings.json"
GAP_HOURS = 12  # a reading that started late yesterday is not repeated early this morning
AT_ONCE = 6  # after an interruption of the chains, the backlog is spread over several passes


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def last_hour(reading, now):
    """The latest planned start already passed, with its cron expression."""
    found = []
    for at in reading["at"]:
        minute, hour = map(int, at.split())
        planned = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        found.append((planned if planned <= now else planned - timedelta(days=1), f"{at} * * *"))
    return max(found)


def mine(reading, runs):
    return [r for r in runs if r["event"] in ("schedule", "workflow_dispatch") and r["head_branch"] == "main"
            and r["display_title"] == reading.get("title", r["display_title"])]


def looked_back(readings):
    """Hours of history each workflow needs: a day and a margin, or its own gap when it is longer."""
    hours = {}
    for reading in readings:
        hours[reading["workflow"]] = max(hours.get(reading["workflow"], 30), reading.get("gapHours", 0) + 1)
    return hours


def due(readings, since, history, now):
    """(reading, slot) to start now, the longest overdue first."""
    found = []
    for reading in readings:
        planned, slot = last_hour(reading, now)
        if planned < since:
            continue
        runs = mine(reading, history[reading["workflow"]])
        starts = [instant(r["created_at"]) for r in runs]
        today = [r for r in runs if instant(r["created_at"]) >= planned]
        if "retryHours" in reading and len(today) == 1 and today[0].get("conclusion") == "failure" \
                and now - instant(today[0]["created_at"]) >= timedelta(hours=reading["retryHours"]):
            found.append((planned, reading, slot))  # Once more, hours later: these public services are sometimes down.
            continue
        if starts and (max(starts) >= planned or now - max(starts) < timedelta(hours=reading.get("gapHours", GAP_HOURS))):
            continue
        found.append((planned, reading, slot))
    return [(reading, slot) for _, reading, slot in sorted(found, key=lambda row: row[0])][:AT_ONCE]


def api(*args, body=None):
    done = subprocess.run(["gh", "api", *args, *(["--input", "-"] if body else [])], input=json.dumps(body) if body else None,
                          text=True, capture_output=True, timeout=60)
    if done.returncode:
        raise SystemExit(f"GitHub did not answer: {done.stderr.strip()[:300]}")
    return json.loads(done.stdout) if done.stdout.strip() else None


def runs_since(workflow, start, get=api):
    rows, page = [], 1
    while True:
        answer = get(f"repos/{REPO}/actions/workflows/{workflow}/runs?branch=main&created=%3E%3D{start:%Y-%m-%dT%H:%M:%SZ}&per_page=100&page={page}")
        rows += answer["workflow_runs"]
        if len(rows) >= answer["total_count"]:
            return rows
        if not answer["workflow_runs"] or page == 10:
            raise SystemExit(f"{workflow}: incomplete history, nothing started")
        page += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", action="store_true", help="really start what is due")
    args = parser.parse_args()
    config, now = json.loads(CONFIG.read_text()), datetime.now(timezone.utc)
    history = {w: runs_since(w, now - timedelta(hours=h)) for w, h in looked_back(config["readings"]).items()}
    todo = due(config["readings"], instant(config["since"]), history, now)
    for reading, slot in todo:
        print(f"{reading['workflow']} {slot}")
        if args.start:
            body = {"ref": "main", **({"inputs": {"slot": slot}} if reading.get("slot") else {})}
            api("-X", "POST", f"repos/{REPO}/actions/workflows/{reading['workflow']}/dispatches", body=body)
    print(f"{len(todo)} reading(s) due")
    if todo and args.start:
        time.sleep(20)  # the next pass must see these starts in the history


if __name__ == "__main__":
    main()
