#!/usr/bin/env python3
"""Preserved France secondary parsers with archived-price guard."""

from __future__ import annotations

import argparse
import json
import hashlib
from datetime import datetime
import shutil
import subprocess
import sys
from pathlib import Path

from v9_rebuild.electroverse import ROOT

SCRIPT = Path("scripts/refresh_fixed_tariffs_france_secondary.py")
DATA = tuple(Path("data/operator_direct") / f"{name}.json" for name in (
    "indigo_official_france", "indigo_recharge_official_france",
    "interparking_tariff_rules_france", "seolis_alterbase_tariff_rules_france_2026"))
REPORT = Path("reports/fixed-tariff-refresh-france-secondary-latest.json")
DIAGNOSTIC = Path("secondary-diagnostic.json")
OPERATORS = {"INDIGO": DATA[:2], "Interparking France": DATA[2:3], "SEOLIS AlterBase": DATA[3:]}
SAFE_REASONS = {"http_error", "transport", "missing_or_ambiguous_value", "value_out_of_range", "section_missing", "unexpected_source_error"}
SAFE_STATUSES = {"unchanged", "changed", "failed_keep_last_valid"}


def observe_failed_sources(out: Path, seeds: dict[Path, Path]) -> dict:
    """Independent parser evidence only. Never an importable tariff receipt."""
    report = {}
    try:
        report = json.loads((out / REPORT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    rows = report.get("results") if isinstance(report, dict) else None
    date = report.get("generatedAt") if isinstance(report, dict) else None
    try:
        valid_date = isinstance(date, str) and datetime.fromisoformat(date).tzinfo is not None
    except (ValueError, TypeError):
        valid_date = False
    results = []
    for operator, paths in OPERATORS.items():
        candidates = [r for r in rows if isinstance(r, dict) and r.get("operator") == operator] if isinstance(rows, list) else []
        row = {"operator": operator, "status": "held", "reason": "source_report_missing_or_ambiguous"}
        failed = [r for r in candidates if r.get("status") == "failed_keep_last_valid"]
        if failed:
            row["reason"] = "source_failed"
            if len(failed) == 1:
                reason = failed[0].get("reasonKind")
                if isinstance(reason, str) and reason in SAFE_REASONS:
                    row["reason"] = reason
                code = failed[0].get("httpStatus")
                if type(code) is int and 100 <= code <= 599:
                    row["httpStatus"] = code
        elif len(candidates) == len(paths) and {r.get("path") for r in candidates} == {str(p) for p in paths}:
            states = [r.get("status") for r in candidates]
            row["sourceStatuses"] = [v if isinstance(v, str) and v in SAFE_STATUSES else "unknown" for v in states]
            row["reason"] = "changed_or_unverified_scope"
            if states == ["unchanged"] * len(paths) and valid_date:
                proof = []
                try:
                    for p in paths:
                        before = json.loads(seeds[p].read_text(encoding="utf-8"))
                        raw = (out / p).read_bytes()
                        after = json.loads(raw)
                        refresh = after.get("refresh")
                        expected = "validated_partial_public_rate_preserved" if operator == "INDIGO" else "validated"
                        if not isinstance(refresh, dict) or refresh.get("lastResult") != expected or refresh.get("refreshedAt") != date:
                            raise ValueError("refresh_not_verified")
                        for k in ("refresh", "generatedAt", "retrievedAt", "date"):
                            before.pop(k, None)
                            after.pop(k, None)
                        if before != after:
                            raise ValueError("archived_values_changed")
                        if (out / "data/tariff_history" / (p.stem + ".jsonl")).exists():
                            raise ValueError("source_created_price_history")
                        proof.append({"path": str(p), "sha256": hashlib.sha256(raw).hexdigest()})
                    row.update(status="unchanged_under_existing_parser_review_only", reason="archived_values_unchanged", observedAt=date, files=proof)
                except (ValueError, OSError, TypeError, KeyError, AttributeError):
                    row["reason"] = "candidate_scope_not_verified"
        results.append(row)
    payload = {"schemaVersion": 1, "source": "FR:fixed_tariff_secondary", "status": "partial_review_only", "publication": False, "tariffDateRenewed": False, "sources": results}
    (out / DIAGNOSTIC).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def validate_output(out: Path, seeds: dict[Path, Path] | None = None) -> dict:
    seeds = seeds or {path: ROOT / path for path in DATA}
    report = json.loads((out / REPORT).read_text(encoding="utf-8"))
    rows = report.get("results")
    if (not isinstance(rows, list) or len(rows) != len(DATA)
            or any(row.get("status") != "unchanged" for row in rows)
            or len({row.get("path") for row in rows}) != len(DATA)):
        raise ValueError("France secondary parser failed or source price changed")
    for path in DATA:
        before = json.loads(seeds[path].read_text(encoding="utf-8"))
        after = json.loads((out / path).read_text(encoding="utf-8"))
        for key in ("refresh", "generatedAt", "retrievedAt", "date"):
            before.pop(key, None)
            after.pop(key, None)
        if before != after:
            raise ValueError("France secondary archived tariff changed")
    history = out / "data/tariff_history"
    if history.exists() and list(history.glob("*.jsonl")):
        raise ValueError("France secondary created price-change history")
    return report


def run(out: Path, *, seeds: dict[Path, Path] | None = None, runner=subprocess.run) -> None:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("France secondary workspace must be off checkout")
    seeds = seeds or {path: ROOT / path for path in DATA}
    for source, dest in ((ROOT / SCRIPT, out / SCRIPT), *((seeds[path], out / path) for path in DATA)):
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    result = runner([sys.executable, str(out / SCRIPT)], cwd=out, capture_output=True,
                    text=True, timeout=300, check=False)
    if result.returncode:
        observe_failed_sources(out, seeds)
        raise RuntimeError("Historical France secondary refresh failed; independent source evidence retained for review")
    try:
        validate_output(out, seeds)
    except (ValueError, OSError, TypeError):
        observe_failed_sources(out, seeds)
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.out)


if __name__ == "__main__":
    main()
