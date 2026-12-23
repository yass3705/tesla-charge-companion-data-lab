#!/usr/bin/env python3
"""Run the preserved France fixed-tariff watch against isolated last-good files."""

from __future__ import annotations

import argparse
import json
import hashlib
from datetime import datetime
import re
import shutil
import subprocess
import sys
from pathlib import Path

from v9_rebuild.electroverse import ROOT

SCRIPT = Path("scripts/refresh_fixed_tariffs_france_watch.py")
DATA = tuple(Path("data/operator_direct") / name for name in (
    "dream_energy_promotional_tariff_france_2026.json",
    "soregies_tariff_rules_france_2026.json",
    "mobive_official_france.json"))
REPORT = Path("reports/fixed-tariff-refresh-france-watch-latest.json")


OPS=("Dream Energy","Sorégies Mobilités","Mobive")
def observe_partial(out: Path,seeds:dict[Path,Path],dest:Path) -> dict:
    """Independent reviewed evidence. This cannot be an importable collection."""
    if dest.exists():raise ValueError("partial_watch_requires_new_directory")
    rows=[];report={}
    try:report=json.loads((out/REPORT).read_text(encoding="utf-8"))
    except (ValueError,OSError):pass
    src=report.get("results",[])
    for operator,path in zip(OPS,DATA):
        row={"operator":operator,"status":"held","reason":"missing_or_ambiguous_source_report"}
        candidates=[x for x in src if isinstance(x,dict) and x.get("operator")==operator] if isinstance(src,list) else []
        if len(candidates)==1:
            raw=candidates[0];status=raw.get("status")
            row["sourceStatus"]=status if status in {"unchanged","changed","baseline_established","source_context_changed_review_required","failed_keep_last_valid"} else "unknown"
            if status=="failed_keep_last_valid":
                row["reason"]=raw.get("reason") if raw.get("reason") in {"http_error","transport","source_shape_or_ambiguous_value","unexpected_source_error"} else "source_failed"
                code=raw.get("httpStatus")
                if type(code) is int and 100<=code<=599:row["httpStatus"]=code
            elif status=="unchanged":
                try:
                    before=json.loads(seeds[path].read_text());after=json.loads((out/path).read_text())
                    refresh=after.pop("refresh",None);before.pop("refresh",None)
                    if before!=after or not isinstance(refresh,dict) or refresh.get("lastResult")!="unchanged" or refresh.get("refreshedAt")!=report.get("generatedAt"):
                        raise ValueError("watch_price_or_scope_changed")
                    t=datetime.fromisoformat(refresh["refreshedAt"])
                    if t.tzinfo is None:raise ValueError("watch_time")
                    if operator!="Dream Energy":
                        sig=refresh.get("semanticTariffContextSha256")
                        if not isinstance(sig,str) or not re.fullmatch(r"[a-f0-9]{64}",sig):raise ValueError("watch_semantic_hash")
                    q=dest/"verified"/path.name;q.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(out/path,q)
                    row={"operator":operator,"status":"verified_independent_unchanged","sourceStatus":status,
                         "observedAt":refresh["refreshedAt"],"file":"verified/"+path.name,
                         "sha256":hashlib.sha256(q.read_bytes()).hexdigest(),"publication":False}
                except (ValueError,OSError,KeyError,TypeError):
                    row["reason"]="candidate_scope_not_verified"
            else:
                row["reason"]="changed_or_unverified_scope"
                # A changed headline is only a candidate, not enough to update
                # every EVSE's complete charging/parking/roaming policy.
                value=raw.get("eurPerKwh")
                if type(value) in (float,int) and 0.001<=value<=5:row["observedHeadlineEurPerKwh"]=value
        rows.append(row)
    payload={"schemaVersion":1,"source":"FR:fixed_tariff_watch","status":"partial_review_only",
        "publication":False,"results":rows}
    dest.mkdir(parents=True,exist_ok=True)
    (dest/"review.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n")
    return payload

def validate_output(out: Path, seeds: dict[Path, Path] | None = None) -> dict:
    seeds = seeds or {item: ROOT / item for item in DATA}
    report = json.loads((out / REPORT).read_text(encoding="utf-8"))
    rows = report.get("results")
    if not isinstance(rows, list) or len(rows) != 3:
        raise ValueError("France fixed watch report incomplete")
    expected = {"Dream Energy": "unchanged", "Sorégies Mobilités": "unchanged", "Mobive": "unchanged"}
    if {row.get("operator"): row.get("status") for row in rows} != expected:
        raise ValueError("France fixed watch needs source or price review")
    for relative in DATA:
        before = json.loads(seeds[relative].read_text(encoding="utf-8"))
        after = json.loads((out / relative).read_text(encoding="utf-8"))
        before.pop("refresh", None)
        after.pop("refresh", None)
        if before != after:
            raise ValueError("France fixed watch altered archived tariff values")
    return report


def run(out: Path, *, seeds: dict[Path, Path] | None = None, runner=subprocess.run) -> None:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("France fixed watch workspace must be off checkout")
    seeds = seeds or {item: ROOT / item for item in DATA}
    for source, target in ((ROOT / SCRIPT, out / SCRIPT),
                           *((seeds[item], out / item) for item in DATA)):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    result = runner([sys.executable, str(out / SCRIPT)], cwd=out, capture_output=True,
                    text=True, timeout=300, check=False)
    if result.returncode:
        observe_partial(out,seeds,out.parent/"partial-watch")
        raise RuntimeError("Historical France fixed watch failed; independent evidence retained for review")
    try:
        validate_output(out,seeds)
    except (ValueError,OSError):
        observe_partial(out,seeds,out.parent/"partial-watch")
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.out)


if __name__ == "__main__":
    main()
