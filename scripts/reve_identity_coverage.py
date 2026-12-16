#!/usr/bin/env python3
"""Compare REVE identities without treating a supplier count as coverage."""
from __future__ import annotations

import argparse
import gzip
import json
from datetime import datetime
from pathlib import Path

STREAMS = {"tariff": "reve_connector_tariffs_raw.json.gz",
           "status": "reve_operational_status_raw.json.gz"}


def timestamp(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("A time zone is required")
    return dt


def ids(value):
    if not isinstance(value, list) or any(type(v) is not str or not v or v.strip() != v for v in value):
        raise ValueError("Expected exact, non-empty identities")
    identities = set(value)
    if len(identities) != len(value):
        raise ValueError("Duplicate reference identity")
    return identities


def reference(doc):
    if doc.get("schemaVersion") != 1 or doc.get("source") != "REVE" or doc.get("country") != "ES":
        raise ValueError("Unsupported reference")
    if type(doc.get("scopeId")) is not str or not doc["scopeId"].strip():
        raise ValueError("Reference scope is required")
    if doc.get("consistency") not in {"point_in_time", "rolling"}:
        raise ValueError("Reference must declare whether it represents a single point in time")
    timestamp(doc["capturedAt"])
    streams = doc["expectedIdentities"]
    if set(streams) != set(STREAMS):
        raise ValueError("Tariff and status eligibility must be supplied separately")
    return {stream: ids(streams[stream]) for stream in STREAMS}


def audit(start, observed, end=None, announced=None):
    """Report exact-set comparisons; do not authorize any publication."""
    initial = reference(start)
    if set(observed) != set(STREAMS):
        raise ValueError("Missing or unexpected stream")
    final = reference(end) if end is not None else None
    if end is not None and (start["scopeId"] != end["scopeId"] or
                            timestamp(start["capturedAt"]) >= timestamp(end["capturedAt"])):
        raise ValueError("Comparison requires the same scope and a later reference")
    result = {"scopeId": start["scopeId"], "referenceDate": start["capturedAt"],
              "referenceConsistency": start["consistency"], "streams": {}}
    if end is not None:
        result.update(comparisonDate=end["capturedAt"], comparisonConsistency=end["consistency"])
    for stream, expected in initial.items():
        seen = ids(observed[stream])
        if not expected:
            raise ValueError("Empty eligibility cannot establish coverage")
        row = {"expectedAtReference": len(expected), "observedUnique": len(seen),
               "observedFromReference": len(expected & seen), "referenceNotObserved": len(expected - seen),
               "observedOutsideReference": len(seen - expected)}
        announced_count = (announced or {}).get(stream)
        if announced_count is not None:
            if type(announced_count) is not int or announced_count < 0:
                raise ValueError("Invalid supplier count")
            row.update(lastSupplierCount=announced_count, supplierCountDelta=announced_count - len(seen))
        if final is not None:
            later = final[stream]
            if not later:
                raise ValueError("Empty later eligibility cannot establish coverage")
            row.update(referenceOnly=len(expected - later), comparisonOnly=len(later - expected),
                       listedInBothNotObserved=len((expected & later) - seen),
                       comparisonOnlyNotObserved=len((later - expected) - seen),
                       comparisonNotObserved=len(later - seen))
        result["streams"][stream] = row
    return result


def read_observation(folder):
    state = json.loads((folder / "tariff_status_stream_state.json").read_text(encoding="utf-8"))
    if state.get("source") != "REVE" or state.get("country") != "ES":
        raise ValueError("Not a REVE Spain observation")
    observed = {}
    for stream, name in STREAMS.items():
        with gzip.open(folder / name, "rt", encoding="utf-8") as file:
            rows = json.load(file)
        if not isinstance(rows, dict) or len(rows) != state.get(stream + "RowsStored"):
            raise ValueError("Observation does not match its stored row counts")
        observed[stream] = list(rows)
    return observed, {stream: state.get(stream + "TotalCount") for stream in STREAMS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--comparison", type=Path)
    parser.add_argument("--verified-generation", type=Path, required=True)
    args = parser.parse_args()
    start = json.loads(args.reference.read_text(encoding="utf-8"))
    end = json.loads(args.comparison.read_text(encoding="utf-8")) if args.comparison else None
    observed, announced = read_observation(args.verified_generation)
    print(json.dumps(audit(start, observed, end, announced), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
