#!/usr/bin/env python3
"""Isolate the preserved Delmonicos semantic watch without changing tariff values."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from v9_rebuild.electroverse import ROOT
from v9_rebuild.failure_diagnostics import contract_line, historical_failure

SCRIPT = Path("scripts/refresh_fixed_tariffs_france_delmonicos.py")
DATA = Path("data/operator_direct/delmonicos_direct_france_20261001.json")
REPORT = Path("reports/fixed-tariff-refresh-france-delmonicos-latest.json")


def validate_output(out: Path, seed: Path = ROOT / DATA) -> dict:
    before = json.loads(seed.read_text(encoding="utf-8"))
    after = json.loads((out / DATA).read_text(encoding="utf-8"))
    report = json.loads((out / REPORT).read_text(encoding="utf-8"))
    old = dict(before)
    new = dict(after)
    old.pop("refresh", None)
    new.pop("refresh", None)
    entries = report.get("sources")
    mapped = (after.get("directMapped") or {}).get("stations") or []
    diagnostics = []
    def fail(code, **fields):
        diagnostics.append(contract_line(code, **fields))
    if old != new:
        fail("delmonicos_seed_changed")
    if after.get("country") != "FR":
        fail("delmonicos_country")
    if not isinstance(entries, list):
        fail("delmonicos_sources_schema")
    else:
        if len(entries) != 2:
            fail("delmonicos_sources_count", expected=2, observed=len(entries))
        if {item.get("url") for item in entries} != set(before["refresh"]["sourceHashes"]):
            fail("delmonicos_source_keys")
        source_keys = list(before["refresh"]["sourceHashes"])
        for index, item in enumerate(entries):
            if item.get("status") != "unchanged":
                url = item.get("url")
                source_index = source_keys.index(url) if url in source_keys else index
                fail("delmonicos_source_status", sourceIndex=source_index, status=item.get("status"))
    if after.get("refresh", {}).get("lastResult") != "validated":
        fail("delmonicos_last_result", status=after.get("refresh", {}).get("lastResult"))
    for index, station in enumerate(mapped):
        if (station.get("directTariff") or {}).get("energyEurPerKwh") != report.get("delmonicosOrneTariffEurPerKwh"):
            fail("delmonicos_tariff_mismatch", stationIndex=index)
    expected_resolved = len(mapped) + len((after.get("migratedFreshmileHomecourt") or {}).get("stations") or [])
    if report.get("resolvedStations") != expected_resolved:
        fail("delmonicos_resolved_count", expected=expected_resolved, observed=report.get("resolvedStations"))
    if diagnostics:
        raise ValueError("Delmonicos source changed or preserved tariff altered\n" + "\n".join(diagnostics))
    return after


def run(out: Path, *, seed: Path = ROOT / DATA, runner=subprocess.run) -> None:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("Delmonicos workspace must be off checkout")
    for source, target in ((ROOT / SCRIPT, out / SCRIPT), (seed, out / DATA)):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    result = runner([sys.executable, str(out / SCRIPT)], cwd=out, capture_output=True,
                    text=True, timeout=300, check=False)
    if result.returncode:
        raise historical_failure("Historical Delmonicos watch failed", result, source_file=SCRIPT.name)
    validate_output(out, seed)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.out)


if __name__ == "__main__":
    main()
