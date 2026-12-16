"""REVE cycle planning: one verified worker, no external side effects."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile

# Conservative UTC cut-off: the confirmed September 3 expiry has no hour.
KEY_STOP = datetime(2027, 9, 3, tzinfo=timezone.utc)
START_PARENT = 49755462629
START_GENERATION = "8da3f6d3a1018d79c453b457abb96f9a00d76491491f881ba3783cd820e81a8b"

def stamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Unzoned provider timestamp")
    return dt

def decision(receipt, parent, state, now):
    if now + timedelta(minutes=20) >= KEY_STOP:
        return "expired"
    if not receipt or not parent:
        return "unverified"
    initial = (receipt.get("runId"), receipt.get("generation"), receipt.get("state")) == (
        START_PARENT, START_GENERATION, "supplier_error")
    cycle = receipt.get("cycleId")
    if type(cycle) is not int and not initial:
        return "legacy"
    if initial or state.get("complete") is True or state.get("reconciliationRequired") is True:
        valid_after = stamp(parent["updated_at"]) + timedelta(hours=1) if initial else datetime.min.replace(tzinfo=timezone.utc)
        for k in ("quotaUntil", "cooldownUntil"):
            if state.get(k):
                valid_after = max(valid_after, stamp(state[k]))
        return "restart" if now >= valid_after else "wait"
    return "advance"

def seed(checkpoint, save, files):
    from scripts.reve_es_stream_collect import default_state, save_gzip
    state = default_state()
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        (root / files[0]).write_text(json.dumps(state))
        save_gzip(root / files[1], {})
        save_gzip(root / files[2], {})
        (root / files[3]).write_text(json.dumps({"mode": "seed-probe",
                                                "stateAfter": state,
                                                "requestsAttempted": 0}))
        save(root, checkpoint)
