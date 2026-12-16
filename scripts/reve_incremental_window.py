"""Plan a REVE date_from shadow query from independently attested coverage.

No network, credentials, publication or implicit advancement. A run timestamp
dates the observation: it is not evidence that a provider window is complete.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from urllib.parse import urlencode

ENDPOINTS = {"tariff": "/connectors/tariffs", "status": "/evses/operational_status"}


def utc(value):
    if not isinstance(value, str):
        raise ValueError("Explicit timestamp required")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("Timestamp must include a UTC offset")
    return dt.astimezone(timezone.utc)


def plan(receipt, stream, now, overlap=timedelta(days=1)):
    if (receipt.get("source"), receipt.get("country"), receipt.get("stream")) != ("REVE", "ES", stream):
        raise ValueError("Wrong REVE stream or scope")
    if (receipt.get("coverageVerified") is not True
            or receipt.get("evidenceKind") != "exact_eligible_identities"
            or re.fullmatch(r"[a-f0-9]{64}", str(receipt.get("evidenceSha256"))) is None):
        raise ValueError("Independent coverage evidence required; run dates alone are not sufficient")
    through = utc(receipt.get("verifiedThrough"))
    observed = utc(receipt.get("observedAt"))
    if now.tzinfo is None or not through <= observed <= now or overlap <= timedelta(0):
        raise ValueError("Invalid coverage dates or overlap")
    earliest = (through - overlap).isoformat().replace("+00:00", "Z")
    return {"stream": stream, "verifiedThrough": through.isoformat(), "dateFrom": earliest,
            "request": ENDPOINTS[stream] + "?" + urlencode({"date_from": earliest, "limit": 100, "page": 1}),
            "mode": "shadow_only", "advancesCoverage": False,
            "hasProviderUpperBound": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--stream", required=True, choices=ENDPOINTS)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
    print(json.dumps(plan(receipt, args.stream, datetime.now(timezone.utc)), sort_keys=True))


if __name__ == "__main__":
    main()
