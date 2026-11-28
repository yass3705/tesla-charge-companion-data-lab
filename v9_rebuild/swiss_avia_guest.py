#!/usr/bin/env python3
"""Isolated execution of the preserved AVIA guest collector and exact national reconciliation."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from v9_rebuild.orchestrator import ROOT
from v9_rebuild.failure_diagnostics import contract_line, historical_failure, observed_http_statuses

COLLECT = Path("scripts/collect_avia_switzerland_guest.py")
RECONCILE = Path("scripts/reconcile_avia_switzerland_guest.py")
NATIONAL = Path("data/national/switzerland_oicp_source.json.gz")
OUTPUT = Path("data/switzerland/avia-guest-direct-tariffs.json")
REPORT = Path("docs/switzerland-avia-guest-reconciliation-2026-09-29.json")
INPUT_SHA = Path("input-national-sha256.json")


def validate_output(out: Path) -> dict:
    meta = json.loads((out / INPUT_SHA).read_text(encoding="utf-8"))
    national = out / NATIONAL
    if meta.get("source") != str(NATIONAL) or hashlib.sha256(national.read_bytes()).hexdigest() != meta.get("sha256"):
        raise ValueError("AVIA national source SHA mismatch")
    data = json.loads((out / OUTPUT).read_text(encoding="utf-8"))
    report = json.loads((out / REPORT).read_text(encoding="utf-8"))
    rows = data.get("connectors")
    if (data.get("schemaVersion") != 1 or data.get("country") != "CH" or data.get("operatorId") != "CH*AVI"
            or not isinstance(rows, list) or data.get("failures") or data.get("mapErrors")
            or report.get("operatorId") != "CH*AVI" or report.get("collectorFailures") or report.get("collectorMapErrors")):
        raise ValueError("AVIA collector or reconciliation incomplete")
    identities = [(row.get("evseId"), row.get("connectorInternalId")) for row in rows]
    if any(not a or not b for a, b in identities) or len(identities) != len(set(identities)):
        raise ValueError("AVIA connector identities invalid")
    for row in rows:
        price = row.get("price") or {}
        if price.get("pricePerKwhInclVat") is None or not price.get("currency"):
            raise ValueError("AVIA guest price component missing")
    counts = data.get("counts") or {}
    rc = report.get("counts") or {}
    if (counts.get("pricedConnectors") != len(rows)
            or counts.get("uniquePricedEvses") != len({a for a, _ in identities})
            or rc.get("matchedNationalEvseCount", 0) + rc.get("missingNationalEvseCount", 0) != rc.get("nationalEvseCount")
            or rc.get("guestPricedConnectorCount") != len(rows)
            or report.get("policy", {}).get("exactEvseMatch") is not True):
        raise ValueError("AVIA technical counts or exact scope invalid")
    if any(term in (out / OUTPUT).read_text(encoding="utf-8").lower() for term in ("subscription-key", "authorization", "bearer ", "ocp-apim")):
        raise ValueError("AVIA output contains credential marker")
    return report


def failed_guest_diagnostics(result, output: Path) -> list[str]:
    rows = []
    stderr = str(getattr(result, "stderr", None) or "")
    if getattr(result, "returncode", None) == 2 and "Missing AVIA_APIM_SUBSCRIPTION_KEY" in stderr.splitlines():
        rows.append(contract_line("avia_missing_credential"))
    if not output.is_file():
        return rows
    try:
        data = json.loads(output.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return rows
    if not isinstance(data, dict):
        return rows
    counts = data.get("counts") or {}
    if isinstance(counts, dict):
        rows.append(contract_line("avia_summary", **{k: counts.get(k) for k in ("mapLocations", "pricedConnectors", "uniquePricedEvses", "failures", "mapErrors")}))
    for key in ("mapErrors", "failures"):
        for index, unit in enumerate(data.get(key) or []):
            if not isinstance(unit, dict):
                continue
            err = unit.get("error")
            statuses = observed_http_statuses(err) if isinstance(err, str) else []
            price = err if isinstance(err, dict) else {}
            fields = {"stage": unit.get("stage"), "unitIndex": index, "httpStatus": statuses[-1] if statuses else None, "priceReason": price.get("reason"), "observed": price.get("count"), "evseId": unit.get("evseId"), "stationUuid": unit.get("locationId"), "bbox": unit.get("bbox"), "locationStatus": unit.get("locationStatus")}
            rows.append(contract_line("avia_unit_failure", **fields))
    for unit in data.get("recovery") or []:
        if isinstance(unit, dict):
            rows.append(contract_line("avia_recovery", retryPass=unit.get("pass"), previousFailures=unit.get("previousFailures"), remainingFailures=unit.get("remainingFailures"), stationUuid=unit.get("locationId")))
    return rows

def run(out: Path, national: Path, *, runner=subprocess.run) -> None:
    out, national = out.resolve(), national.resolve()
    if out == ROOT or ROOT in out.parents or not national.is_file():
        raise ValueError("AVIA collection must run outside checkout with national source")
    raw = gzip.decompress(national.read_bytes())
    json.loads(raw)
    national_copy = out / NATIONAL
    national_copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(national, national_copy)
    (out / INPUT_SHA).write_text(json.dumps({"source": str(NATIONAL), "sha256": hashlib.sha256(national_copy.read_bytes()).hexdigest()}) + "\n")
    for method in (COLLECT, RECONCILE):
        target = out / method
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / method, target)
    for path in (OUTPUT, REPORT):
        (out / path).parent.mkdir(parents=True, exist_ok=True)
    environment = dict(os.environ, AVIA_OUT=str(OUTPUT))
    result = runner([sys.executable, str(out / COLLECT)], cwd=out, env=environment, capture_output=True, text=True, timeout=3000)
    if result.returncode:
        error = historical_failure("Historical AVIA guest collector failed", result, source_file=COLLECT.name)
        details = failed_guest_diagnostics(result, out / OUTPUT)
        raise RuntimeError(str(error) + ("\n" + "\n".join(details) if details else ""))
    bootstrap = """import gzip, io, runpy, urllib.request
from pathlib import Path
source=Path('data/national/switzerland_oicp_source.json.gz')
def offline_open(request, timeout=None):
    if request.full_url != 'https://data.geo.admin.ch/ch.bfe.ladestellen-elektromobilitaet/data/oicp/ch.bfe.ladestellen-elektromobilitaet.json':
        raise ValueError('Unexpected Swiss national URL')
    return io.BytesIO(gzip.decompress(source.read_bytes()))
urllib.request.urlopen=offline_open
runpy.run_path('scripts/reconcile_avia_switzerland_guest.py', run_name='__main__')
"""
    reconciled = subprocess.run([sys.executable, "-c", bootstrap], cwd=out, capture_output=True, text=True, timeout=300)
    if reconciled.returncode:
        raise historical_failure("Historical AVIA national reconciliation failed", reconciled, source_file=RECONCILE.name)
    validate_output(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--national", type=Path, required=True)
    args = parser.parse_args()
    run(args.out, args.national)


if __name__ == "__main__":
    main()
