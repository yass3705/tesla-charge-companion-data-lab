#!/usr/bin/env python3
"""Run Shell Recharge first-party station evidence with complete sample gate."""

from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
import json
import shutil
import subprocess
import sys
from pathlib import Path

from v9_rebuild.electroverse import ROOT
from v9_rebuild.failure_diagnostics import historical_failure, emit_contract

SCRIPT = Path("scripts/shell_recharge_official.py")
TEMP = Path("out/shell_recharge/shell_recharge_official_france.json")
TEMP_REPORT = Path("out/shell_recharge/SUMMARY.md")
OUTPUT = Path("data/operator_direct/shell_recharge_official_france.json")
REPORT = Path("reports/shell_recharge/latest_summary.md")


def validate_output(out: Path) -> dict:
    payload = json.loads((out / OUTPUT).read_text(encoding="utf-8"))
    archived = json.loads((ROOT / OUTPUT).read_text(encoding="utf-8"))
    direct = (payload.get("operatorDirect") or {}).get("fastShellRechargeWithShellApp") or {}
    samples = (payload.get("operatorDirect") or {}).get("renderedFirstPartySamples") or {}
    evidence = payload.get("sourceEvidence") or {}
    checks = payload.get("representativeStationChecks") or []
    source_rows = evidence.get("sources") or []
    expected_keys = {"sommesous", "roussillon", "cestas", "lesSalles", "criquetot"}
    # Each predicate keeps the historical strict gate and has a stable index.
    rules = (
        lambda: payload.get("schemaVersion") == "1.3.0",  # 0
        lambda: payload.get("dataset") == "shell-recharge-official-france",
        lambda: payload.get("country") == "FR",
        lambda: payload.get("operator") == "Shell Recharge",
        lambda: payload.get("publicationStatus") == "candidate_validated_source",
        lambda: direct.get("uniformAcrossFastShellRechargeStations") is None,  # 5
        lambda: direct.get("exactStationLookupRecommended") is True,
        lambda: direct.get("representativeCurrentEurPerKwh") == archived["operatorDirect"]["fastShellRechargeWithShellApp"]["representativeCurrentEurPerKwh"],
        lambda: payload.get("fees", {}).get("representativeShellAppSessionFeeEur") == archived["fees"]["representativeShellAppSessionFeeEur"],
        lambda: payload.get("roaming", {}).get("operatorDirect") is False,
        lambda: not payload.get("technical", {}).get("stationRenderErrors"),  # 10
        lambda: samples.get("count") == len(expected_keys),
        lambda: len(checks) == len(expected_keys),
        lambda: {row.get("key") for row in checks} == expected_keys,
        lambda: all(row.get("eurPerKwh") == direct.get("representativeCurrentEurPerKwh") for row in checks),
        lambda: len(source_rows) == 10,  # 15
        lambda: all(row.get("httpStatus") == 200 for row in source_rows),
        lambda: evidence.get("officialOnly") is True,
        lambda: bool((out / REPORT).read_text(encoding="utf-8").strip()),
    )
    failed = []
    for index, predicate in enumerate(rules):
        try:
            matched = bool(predicate())
        except (KeyError, TypeError, AttributeError, OSError, UnicodeError):
            matched = False
        if not matched:
            failed.append(emit_contract("shell_contract_rule", ruleIndex=index, matched=False))
    # A changed price is review evidence, not permission to change the tariff.
    # Only emit it when the five samples, evidence and all other gates pass.
    if len(failed) == 1 and not rules[7]():
        def micros(value):
            if type(value) not in (int, float):
                return None
            try:
                amount = Decimal(str(value)) * 1000000
                if amount.is_finite() and 0 <= amount <= 10000000 and amount == amount.to_integral_value():
                    return int(amount)
            except (InvalidOperation, ValueError):
                pass
            return None
        observed = micros(direct.get("representativeCurrentEurPerKwh"))
        previous = micros(archived["operatorDirect"]["fastShellRechargeWithShellApp"]["representativeCurrentEurPerKwh"])
        if observed is not None and previous is not None:
            failed.append(emit_contract("shell_review_price", observedPriceMicros=observed,
                                        archivedPriceMicros=previous, sampleCount=len(checks)))
    if failed:
        raise ValueError("Shell official sample completeness, price or channel contract invalid\n" + "\n".join(failed))
    return payload


def run(out: Path, *, runner=subprocess.run) -> None:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("Shell work must be off checkout")
    script = out / SCRIPT
    script.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / SCRIPT, script)
    completed = runner([sys.executable, str(script), "--out", str(out / "out/shell_recharge")],
                       cwd=out, capture_output=True, text=True, timeout=1800, check=False)
    if completed.returncode:
        raise historical_failure("Historical Shell official method failed", completed, source_file=SCRIPT.name)
    for old, new in ((TEMP, OUTPUT), (TEMP_REPORT, REPORT)):
        destination = out / new
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out / old, destination)
    validate_output(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.out)


if __name__ == "__main__":
    main()
