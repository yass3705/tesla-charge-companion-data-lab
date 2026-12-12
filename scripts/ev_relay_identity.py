"""Pure pre-collection guard for a branch-static bounded relay. No network."""
import datetime as dt
import hashlib
import re
from dataclasses import dataclass

PILOT_UNTIL = dt.datetime(2026, 12, 12, 10, tzinfo=dt.timezone.utc)
GAP = dt.timedelta(minutes=15)
ACTIVE = {"queued", "in_progress", "pending", "requested", "waiting"}
BRANCH = "qualify/v9-ev-provider-first-20261206"
COLLECTOR_WORKFLOW = 442921998

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

@dataclass(frozen=True)
class Handoff:
    segment: int
    parent_run: int
    parent_zip: str
    plan_sha: str

    def title(self):
        require(type(self.segment) is int and self.segment in {164,165}, "pilot_segment")
        require(type(self.parent_run) is int and self.parent_run > 0, "parent_id")
        require(all(re.fullmatch(r"[a-f0-9]{64}", s) for s in (self.parent_zip, self.plan_sha)),
                "bad_fingerprint")
        key = hashlib.sha256(f"{self.segment}:{self.parent_run}:{self.parent_zip}:{self.plan_sha}".encode()).hexdigest()
        return f"Electroverse provider-first pilot {self.segment} {key}"

def admit_execution(ticket, rows, expected_total, current_id, now, parent, *, cooldown_until=None):
    """Call inside the shared collector concurrency lock with exact, complete GitHub rows."""
    require(now < PILOT_UNTIL, "pilot_expired")
    require(expected_total == len(rows) == len({row["id"] for row in rows}), "incomplete_run_listing")
    title = ticket.title()
    require(parent["id"] == ticket.parent_run and parent["zip_sha"] == ticket.parent_zip
            and parent["segment"] == ticket.segment - 1
            and parent["branch"] == BRANCH and parent["workflow_id"] == COLLECTOR_WORKFLOW
            and parent["run_attempt"] == 1 and parent["status"] == "completed"
            and parent["conclusion"] == "success" and parent["receipt_verified"] is True,
            "parent_not_verified")
    require(now >= parent["completed_at"] + GAP and (cooldown_until is None or now >= cooldown_until),
            "operating_gap_or_cooldown")
    # Match the entire logical segment, not only the exact key. A recomputed
    # alternate candidate, previous failure, or uncertain dispatch cannot retry it.
    prefix = f"Electroverse provider-first pilot {ticket.segment} "
    attempts = [row for row in rows if row["workflow_id"] == COLLECTOR_WORKFLOW
                and row["branch"] == BRANCH and row.get("title","").startswith(prefix)]
    require(len(attempts) == 1, "duplicate_or_missing_attempt")
    row = attempts[0]
    require(row["id"] == current_id and row["title"] == title and row["status"] == "in_progress"
            and row["event"] == "workflow_dispatch" and row["actor"] == "github-actions[bot]"
            and row["run_attempt"] == 1, "worker_not_verified")
    require(not any(x["id"] != current_id and x["status"] in ACTIVE for x in rows), "collector_occupied")
    return title
