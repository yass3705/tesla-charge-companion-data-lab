"""Prepare and qualify one REVE cycle boundary without changing the last good copy."""
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.reve_es_stream_collect import HARD_LIMIT, default_state, save_gzip
from v9_rebuild.reve_stream import FILES, save_checkpoint, validate_checkpoint, validate_data


def _timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("A timezone is mandatory")
    return dt


def prepare_rollover(last_good: Path, active: Path, now: datetime) -> Path | None:
    """Caller must hold the REVE writer lock; never write into last_good."""
    old, active = last_good.resolve(), active.resolve()
    if old == active or old in active.parents or active in old.parents:
        raise ValueError("Separate last-good and active roots are required")
    if now.tzinfo is None:
        raise ValueError("A timezone is mandatory")
    completed = validate_checkpoint(old)
    if completed is None:
        raise ValueError("Last-good generation is missing")
    state = validate_data(completed, require_complete=True)
    expiries = [state[key] for key in ("quotaUntil", "cooldownUntil") if state.get(key)]
    if not state.get("quotaUntil"):
        raise ValueError("Explicit hourly window is required for a live cycle")
    # Resume in place. Never silently replace a partially collected generation.
    prior = validate_checkpoint(active)
    if prior is not None:
        return prior
    if max(map(_timestamp, expiries)) > now:
        return None
    fresh = default_state()
    for key in ("quotaUntil", "cooldownUntil"):
        fresh[key] = state.get(key)
    fresh["updatedAt"] = now.astimezone(timezone.utc).isoformat()
    report = {"mode": "collect", "generatedAt": fresh["updatedAt"],
              "integrationStatus": fresh["integrationStatus"], "hardRequestLimit": HARD_LIMIT,
              "requestsAttempted": 0, "requestsSucceeded": 0, "requests": [], "plan": [],
              "stateAfter": fresh, "rolloverFromGeneration": completed.name}
    with TemporaryDirectory() as temp:
        seed = Path(temp)
        for name in FILES[1:3]:
            save_gzip(seed / name, {})
        for name, value in ((FILES[0], fresh), (FILES[3], report)):
            (seed / name).write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")
        save_checkpoint(seed, active)
    result = validate_checkpoint(active)
    if result is None or result.name == completed.name:
        raise ValueError("Fresh generation was not retained")
    return result


def eligible_for_promotion(active: Path) -> Path:
    """An incomplete run never replaces the last complete generation."""
    current = validate_checkpoint(active)
    if current is None:
        raise ValueError("Candidate generation absent")
    validate_data(current, require_complete=True)
    return current
