#!/usr/bin/env python3
"""Run the preserved Spain core parsers with archived-price publication guard."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from v9_rebuild.electroverse import ROOT
from v9_rebuild.failure_diagnostics import emit_contract, historical_failure, record_fixed_core_report, record_failed_fixed_core_report

SCRIPT = Path("scripts/refresh_fixed_tariffs_spain_core.py")
DATA = tuple(Path("data/operator_direct") / f"{name}_official_spain.json" for name in
             ("repsol", "eranovum", "wenea", "zunder", "acciona"))
REPORT = Path("reports/fixed-tariff-refresh-spain-latest.json")
REVIEW = Path("docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure/spain-core-reviewed-delta-20261129.json")


def validate_output(out: Path, seeds: dict[Path, Path] | None = None) -> dict:
    seeds = seeds or {path: ROOT / path for path in DATA}
    report = json.loads((out / REPORT).read_text(encoding="utf-8"))
    rows = record_fixed_core_report(report, len(DATA))
    expected_operators = ["Repsol","Eranovum","Wenea","Zunder","ACCIONA"]
    if (not isinstance(rows,list) or len(rows)!=len(DATA)
            or [r.get("operator") for r in rows]!=expected_operators
            or [r.get("path") for r in rows]!=[str(p) for p in DATA]):
        raise ValueError("Spain core source failed or tariff changed")
    review=json.loads((ROOT / REVIEW).read_text(encoding="utf-8"))
    if review.get("reviewStatus")!="candidate_collection_only" or set(review["patches"])!={"Wenea","Zunder"}:
        raise ValueError("Spain core reviewed evidence invalid")
    december=json.loads((ROOT / "docs/v9-rebuild/evidence/spain-reviewed-delta-20261207.json").read_text())
    expected_history={}
    for index,(path,row) in enumerate(zip(DATA,rows)):
        before_raw=json.loads(seeds[path].read_text(encoding="utf-8"))
        before=json.loads(json.dumps(before_raw))
        after=json.loads((out / path).read_text(encoding="utf-8"))
        for key in ("refresh","verifiedAt"):
            before.pop(key,None)
            after.pop(key,None)
        op=row["operator"]
        patch=december.get(op) if op in december and row.get("values")==december[op] else review["patches"].get(op)
        if patch is not None:
            expected=json.loads(json.dumps(before))
            if op == "Repsol":
                expected["publicTariffs"].update(patch)
            else:
                expected.update(patch)
            # An independently verified last-good parent may already contain the reviewed patch.
            # Accept exact unchanged continuation without manufacturing a second history entry.
            if before==after==expected and row.get("status")=="unchanged" and row.get("values")==patch:
                continue
            if row.get("status")!="changed" or row.get("values")!=patch or after!=expected or before==after:
                raise ValueError("Spain core tariff changed outside reviewed evidence")
            expected_history[path.stem+".jsonl"]=before_raw
        elif row.get("status")!="unchanged" or before!=after:
            raise ValueError("Spain core tariff changed outside reviewed evidence\n"+emit_contract("fixed_core_seed_changed",sourceIndex=index))
    history=out / "data/tariff_history"
    actual={p.name:p for p in history.iterdir()} if history.exists() else {}
    if set(actual)!=set(expected_history):
        raise ValueError("Spain core price-change history invalid")
    for name,before in expected_history.items():
        lines=actual[name].read_text(encoding="utf-8").splitlines()
        if len(lines)!=1:
            raise ValueError("Spain core price-change history invalid")
        entry=json.loads(lines[0])
        if entry!={"archivedAt":report.get("generatedAt"),"previous":before}:
            raise ValueError("Spain core price-change history invalid")
    return report


def run(out: Path, *, seeds: dict[Path, Path] | None = None, runner=subprocess.run) -> None:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("Spain core workspace must be off checkout")
    seeds = seeds or {path: ROOT / path for path in DATA}
    for source, dest in ((ROOT / SCRIPT, out / SCRIPT), *((seeds[path], out / path) for path in DATA)):
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    result = runner([sys.executable, str(out / SCRIPT)], cwd=out, capture_output=True,
                    text=True, timeout=300, check=False)
    if result.returncode:
        record_failed_fixed_core_report(out / REPORT, len(DATA))
        raise historical_failure("Historical Spain core refresh failed", result, source_file=SCRIPT.name)
    validate_output(out, seeds)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.out)


if __name__ == "__main__":
    main()
