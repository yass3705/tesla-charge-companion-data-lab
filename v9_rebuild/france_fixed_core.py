#!/usr/bin/env python3
"""Preserved France core fixed-tariff parsers in an isolated workspace."""

from __future__ import annotations

import argparse
import json
import re
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from v9_rebuild.electroverse import ROOT
from v9_rebuild.failure_diagnostics import emit_contract, historical_failure, record_fixed_core_report, record_failed_fixed_core_report

SCRIPT = Path("scripts/refresh_fixed_tariffs_france_core.py")
DATA = tuple(Path("data/operator_direct") / f"{name}.json" for name in (
    "lidl_tariff_rules_france", "lidl_official_france", "stations_e_tariff_rules_france",
    "eborn_easycharge_official_france"))
REPORT = Path("reports/fixed-tariff-refresh-france-core-latest.json")
REVIEW = Path("docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure/stations-e-reviewed-delta-20261129.json")
STATIONS = DATA[2]
PRICE_KEYS = ("ac22OrDc24EurPerKwh", "dc50EurPerKwh")


def validate_output(out: Path, seeds: dict[Path, Path] | None = None) -> dict:
    seeds = seeds or {path: ROOT / path for path in DATA}
    report = json.loads((out / REPORT).read_text(encoding="utf-8"))
    rows = record_fixed_core_report(report, len(DATA))
    if (not isinstance(rows, list) or len(rows) != len(DATA)
            or [row.get("path") for row in rows] != [str(path) for path in DATA]
            or [row.get("operator") for row in rows] != ["Lidl France", "Lidl France", "STATIONS-E", "eborn"]
            or any(row.get("status") not in {"unchanged", "changed"} for row in rows)):
        raise ValueError("France core parser failed or source price changed")
    history = out / "data/tariff_history"
    expected_history = {}
    for index, (path, row) in enumerate(zip(DATA, rows)):
        before = json.loads(seeds[path].read_text(encoding="utf-8"))
        after = json.loads((out / path).read_text(encoding="utf-8"))
        for key in ("refresh", "generatedAt", "retrievedAt"):
            before.pop(key, None)
            after.pop(key, None)
        if before == after and row.get("status") == "unchanged":
            continue
        if index in (0,1) and row.get("status")=="changed":
            evidence=row.get("plusEvidence")
            values=row.get("values",{})
            if (not isinstance(evidence,dict) or set(evidence)!={"parser","scopeSha256","scopeText","rates","promotion"}
                    or evidence["parser"]!="lidl-plus-visible-promotion-v2"
                    or evidence["promotion"]!="prolongement exceptionnel du prix"
                    or not isinstance(evidence["scopeText"],str) or not 1<=len(evidence["scopeText"])<=1200
                    or hashlib.sha256(evidence["scopeText"].encode()).hexdigest()!=evidence["scopeSha256"]
                    or set(evidence["rates"])!={"AC","DC"}
                    or any(type(v) not in (int,float) or not .01<=v<=5 for v in evidence["rates"].values())
                    or values.get("lidlPlus")!={**evidence["rates"],"active":True}
                    or any(rows[i].get("plusEvidence")!=evidence or rows[i].get("values")!=values for i in (0,1))):
                raise ValueError("Lidl Plus current promotion scope unverified")
            for mode in ("AC","DC"):
                matches=re.findall(rf"Sur une borne de type {mode}\s*:\s*([0-9]+[,.][0-9]+)\s*€\s*par\s*kW/?h\s*\(prolongement exceptionnel du prix\)",evidence["scopeText"],re.I)
                if len(matches)!=1 or float(matches[0].replace(",","."))!=evidence["rates"][mode]:
                    raise ValueError("Lidl Plus retained scope evidence mismatch")
            std="directPayment" if index==0 else "operatorDirect.standard"
            plus="lidlPlusActiveOffer" if index==0 else "operatorDirect.lidlPlusActiveOffer"
            def get(obj,key):
                for part in key.split("."):obj=obj[part]
                return obj
            expected=json.loads(json.dumps(before))
            # Only the observed Plus quoted rates, never a changed plan, tariff label,
            # standard rate, validity, access, fees or eMSP policy.
            for mode in ("AC","DC"):
                get(expected,plus)[mode]["eurPerKwh"]=evidence["rates"][mode]
                if get(expected,std)[mode]["eurPerKwh"]!=values["standard"][mode]:
                    raise ValueError("Lidl standard scope changed")
            if after!=expected or get(after,plus)["active"] is not True:
                raise ValueError("Lidl Plus fields changed outside scoped rate evidence")
            keys=[std+".AC.eurPerKwh",std+".DC.eurPerKwh",plus+".AC.eurPerKwh",plus+".DC.eurPerKwh",plus+".active"]
            expected_history[path.stem+".jsonl"]=({k:get(before,k) for k in keys},{k:get(after,k) for k in keys})
            continue
        if path != STATIONS or row.get("status") != "changed":
            raise ValueError("France core archived tariff changed\n" + emit_contract("fixed_core_seed_changed", sourceIndex=index))
        # One reviewed change only; neither all future changes nor other
        # fields, operators, channels, subscriptions or price classes allowed.
        review = json.loads((ROOT / REVIEW).read_text(encoding="utf-8"))
        old = review["previousDirect"]
        new = review["reviewedDirect"]
        if (review.get("source") != "https://stations-e.com/fr"
                or review.get("scope") != "STATIONS-E own-network card/QR 22AC/24DC and 50DC"
                or review.get("reviewStatus") != "candidate_collection_only"
                or set(old) != set(PRICE_KEYS) or set(new) != set(PRICE_KEYS)
                or old != dict.fromkeys(PRICE_KEYS, 0.54)
                or new != dict.fromkeys(PRICE_KEYS, 0.59)
                or any(before["directPayment"].get(k) != old[k] for k in PRICE_KEYS)
                or row.get("values") != {"22AC_or_24DC": new[PRICE_KEYS[0]], "50DC": new[PRICE_KEYS[1]]}):
            raise ValueError("France core source price changed outside reviewed evidence")
        expected = json.loads(json.dumps(before))
        expected["directPayment"].update(new)
        if after != expected:
            raise ValueError("France core archived tariff changed outside reviewed evidence")
        history_name = path.stem + ".jsonl"
        expected_history[history_name] = (
            {"directPayment." + k: old[k] for k in PRICE_KEYS},
            {"directPayment." + k: new[k] for k in PRICE_KEYS})
    actual_history = {p.name: p for p in history.iterdir()} if history.exists() else {}
    if set(actual_history) != set(expected_history):
        raise ValueError("France core unexpected price-change history")
    for name, (old, new) in expected_history.items():
        lines = actual_history[name].read_text(encoding="utf-8").splitlines()
        if len(lines) != 1:
            raise ValueError("France core price-change history invalid")
        entry = json.loads(lines[0])
        if (set(entry) != {"archivedAt", "previousTariffState", "newTariffState"}
                or entry["previousTariffState"] != old or entry["newTariffState"] != new
                or entry["archivedAt"] != report.get("generatedAt")):
            raise ValueError("France core price-change history invalid")
    return report


def run(out: Path, *, seeds: dict[Path, Path] | None = None, runner=subprocess.run) -> None:
    out = out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("France core workspace must be off checkout")
    seeds = seeds or {path: ROOT / path for path in DATA}
    for source, dest in ((ROOT / SCRIPT, out / SCRIPT), *((seeds[path], out / path) for path in DATA)):
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    result = runner([sys.executable, str(out / SCRIPT)], cwd=out, capture_output=True,
                    text=True, timeout=300, check=False)
    if result.returncode:
        record_failed_fixed_core_report(out / REPORT, len(DATA))
        raise historical_failure("Historical France core refresh failed", result, source_file=SCRIPT.name)
    validate_output(out, seeds)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.out)


if __name__ == "__main__":
    main()
