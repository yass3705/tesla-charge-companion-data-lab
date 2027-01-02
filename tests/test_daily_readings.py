"""python3 tests/test_daily_readings.py -v"""
import json, re, sys, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import daily_readings as d

CONFIG = json.loads(d.CONFIG.read_text())
NOW = datetime(2027, 1, 5, 9, 0, tzinfo=timezone.utc)
SINCE = d.instant(CONFIG["since"])


def run(at, title="x", event="workflow_dispatch", branch="main"):
    return {"created_at": at, "display_title": title, "event": event, "head_branch": branch}


def workflow(name):
    text = (ROOT / ".github/workflows" / name).read_text()
    return text, yaml.safe_load(text)


class Parts:
    """The few GitHub expressions used by the conditions, evaluated with Python."""

    def __init__(self, event, schedule=None, slot=None, actor="41898282", attempt=1, **inputs):
        self.names = {"github.ref": "refs/heads/main", "github.event_name": event, "github.event.schedule": schedule or "",
                      "github.actor_id": actor, "github.run_attempt": attempt, "inputs.slot": slot or "",
                      "inputs.reve_stream": False, "inputs.electra_only": False, "inputs.reve_recover_checked": False,
                      "inputs.collection_run": "", **{f"inputs.{k}": v for k, v in inputs.items()}}

    def __call__(self, expression):
        expression = expression.strip().removeprefix("${{").removesuffix("}}")
        out = []
        for part in re.split(r"('(?:[^']|'')*')", expression):
            if part.startswith("'"):
                out.append(repr(part[1:-1].replace("''", "'")))
                continue
            for name in sorted(self.names, key=len, reverse=True):
                part = part.replace(name, f"({self.names[name]!r})")
            part = re.sub(r"!(?!=)", " not ", part).replace("&&", " and ").replace("||", " or ").replace("true", "True").replace("false", "False")
            out.append(part)
        return eval("(" + "".join(out).strip() + ")", {"contains": lambda a, b: b in a, "fromJSON": json.loads, "format": lambda a, *b: a.format(*b),
                                          "always": lambda: True, "success": lambda: True})


class Due(unittest.TestCase):
    reading = {"workflow": "a.yml", "at": ["17 3"]}

    def due(self, runs, now=NOW, **more):
        return d.due([{**self.reading, **more}], SINCE, {"a.yml": runs}, now)

    def test_started_once_a_day_whatever_the_result(self):
        self.assertEqual(self.due([run("2027-01-04T03:40:00Z")])[0][1], "17 3 * * *")
        self.assertEqual(self.due([run("2027-01-05T03:20:00Z")]), [])
        self.assertEqual(self.due([run("2027-01-04T03:40:00Z")], now=NOW.replace(hour=3, minute=10)), [])

    def test_a_late_start_yesterday_is_not_repeated_early_today(self):
        self.assertEqual(self.due([run("2027-01-04T22:00:00Z")], now=NOW.replace(hour=4)), [])
        self.assertEqual(len(self.due([run("2027-01-04T22:00:00Z")], now=NOW.replace(hour=11))), 1)

    def test_only_its_own_starts_on_main_count(self):
        self.assertEqual(len(self.due([run("2027-01-05T08:00:00Z", event="pull_request"), run("2027-01-05T08:00:00Z", branch="b")])), 1)
        self.assertEqual(len(self.due([run("2027-01-05T08:00:00Z", "other")], title="mine")), 1)
        self.assertEqual(self.due([run("2027-01-05T08:00:00Z", "mine")], title="mine"), [])

    def test_two_passes_and_a_long_interruption(self):
        two = {"at": ["8 4", "52 9"], "gapHours": 4}
        self.assertEqual(self.due([run("2027-01-05T04:20:00Z")], now=NOW.replace(hour=10), **two)[0][1], "52 9 * * *")
        self.assertEqual(len(self.due([], now=NOW.replace(hour=10), **two)), 1)

    def test_one_later_try_only_where_asked(self):
        failed = [{**run("2027-01-05T04:00:00Z"), "conclusion": "failure"}]
        self.assertEqual(self.due(failed), [])
        self.assertEqual(len(self.due(failed, retryHours=3)), 1)
        self.assertEqual(self.due(failed, now=NOW.replace(hour=6), retryHours=3), [])
        self.assertEqual(self.due([{**failed[0], "conclusion": "success"}], retryHours=3), [])
        self.assertEqual(self.due([{**failed[0], "conclusion": None}], retryHours=3), [])
        self.assertEqual(self.due([*failed, {**run("2027-01-05T07:10:00Z"), "conclusion": "failure"}], retryHours=3), [])

    def test_nothing_before_the_first_day_and_a_bounded_backlog(self):
        self.assertEqual(self.due([], now=SINCE + timedelta(minutes=30)), [])
        many = [{"workflow": "a.yml", "at": [f"{m} 3"], "title": str(m)} for m in range(20)]
        found = d.due(many, SINCE, {"a.yml": []}, NOW)
        self.assertEqual([r["title"] for r, _ in found], [str(m) for m in range(d.AT_ONCE)])

    def test_incomplete_history_starts_nothing(self):
        with self.assertRaises(SystemExit):
            d.runs_since("a.yml", NOW, get=lambda path: {"total_count": 3, "workflow_runs": []})


class Workflows(unittest.TestCase):
    def test_a_gap_of_several_days_is_looked_back_entirely(self):
        slow = {"workflow": "slow.yml", "at": ["51 2"], "gapHours": 71}
        self.assertEqual(d.looked_back([{"workflow": "a.yml", "at": ["1 1"]}, slow, {"workflow": "slow.yml", "at": ["1 1"]}]), {"a.yml": 30, "slow.yml": 72})
        for at, expected in (("2027-01-03T03:00:00Z", 0), ("2027-01-02T03:00:00Z", 1)):
            self.assertEqual(len(d.due([slow], SINCE, {"slow.yml": [run(at)]}, NOW)), expected, at)

    def test_each_reading_can_be_started_and_has_no_other_timer(self):
        for reading in CONFIG["readings"]:
            _, w = workflow(reading["workflow"])
            on = w[True]
            crons = {c["cron"] for c in on.get("schedule") or []}
            self.assertFalse(crons & {f"{at} * * *" for at in reading["at"]}, reading)
            self.assertIn("workflow_dispatch", on)
            self.assertEqual("slot" in ((on["workflow_dispatch"] or {}).get("inputs") or {}), bool(reading.get("slot")), reading)

    def test_titles_are_the_ones_recognised(self):
        _, w = workflow("v9-daily-direct.yml")
        self.assertEqual(w["run-name"].replace("${{ inputs.slot && ' (timer)' || '' }}", " (timer)"), CONFIG["readings"][0]["title"])
        _, w = workflow("v9-scheduled.yml")
        for reading in CONFIG["readings"]:
            if reading["workflow"] == "v9-scheduled.yml":
                slot = reading["at"][0] + " * * *"
                self.assertEqual(Parts("workflow_dispatch", slot=slot)(w["run-name"]), reading["title"])
        self.assertEqual(Parts("workflow_dispatch", reve_stream=True)(w["run-name"]), "V9 REVE bounded stream")
        self.assertEqual(Parts("schedule", "27 * * * *")(w["run-name"]), "V9 REVE bounded stream")

    # The condition of each job of the grouped collection that a daily hour may open.
    def opened(self, parts):
        _, w = workflow("v9-scheduled.yml")
        found = set()
        for name, job in w["jobs"].items():
            if job.get("needs"):
                continue
            if parts(job["if"]):
                include = ((job.get("strategy") or {}).get("matrix") or {}).get("include")
                found.add((name, tuple(r["source"] for r in (parts(include) if isinstance(include, str) else include or []))))
        return found

    def test_a_timer_start_opens_what_the_schedule_opened(self):
        sources = set()
        for reading in CONFIG["readings"]:
            if reading["workflow"] != "v9-scheduled.yml":
                continue
            slot = reading["at"][0] + " * * *"
            timer = self.opened(Parts("workflow_dispatch", slot=slot))
            self.assertTrue(timer, slot)
            self.assertEqual(timer, self.opened(Parts("schedule", slot)), slot)
            self.assertEqual(self.opened(Parts("workflow_dispatch", slot=slot, actor="1")), set(), slot)
            self.assertEqual(self.opened(Parts("workflow_dispatch", slot=slot, attempt=2)), set(), slot)
            sources |= {s for _, rows in timer for s in rows}
        self.assertTrue({"FR:irve_national", "BE:nap", "FR:sdey", "NL:dotnl", "GB:connected_kerb_operator"} <= sources)

    def test_reve_is_opened_as_before(self):
        self.assertEqual({n for n, _ in self.opened(Parts("workflow_dispatch", reve_stream=True))}, {"reve"})
        self.assertEqual({n for n, _ in self.opened(Parts("schedule", "27 * * * *"))}, {"reve"})


if __name__ == "__main__":
    unittest.main()
