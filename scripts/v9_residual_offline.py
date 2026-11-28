#!/usr/bin/env python3
"""Read-only, network-isolated qualification of exactly the residual G2 scope."""
from __future__ import annotations
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUEST = ROOT / "migration/v9/g2-residual-offline-request.json"
PLAN = ROOT / "docs/v9-rebuild/evidence/renewal-20261128/g2-global-closure/residual-resolution-20261128.json"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--host-netns", required=True)
    args = parser.parse_args()
    if os.readlink("/proc/self/ns/net") == args.host_netns:
        raise SystemExit("Network isolation not established")
    routes = Path("/proc/net/route").read_text().splitlines()[1:]
    if any(line.split()[0] != "lo" for line in routes if line.strip()):
        raise SystemExit("External network route exists")
    request = json.loads(REQUEST.read_bytes())
    plan = json.loads(PLAN.read_bytes())
    registry = json.loads((ROOT / "v9_rebuild/sources.json").read_bytes())["sources"]
    pending = {row["id"] for row in registry if row["github_handoff"] == "unverified"}
    assert len(registry) == 135 and len(pending) == 23
    assert set(request["sources"]) == set(plan["remainingBlocking"]) == pending - set(request["acceptedNonblocking"])
    assert set(request["acceptedNonblocking"]) == {"ES:reve_stream", "ES:reve_national"}
    suites = sorted(set(request["sharedSuites"]) | {suite for values in request["sources"].values() for suite in values})
    retry = request.get("retrySuites")
    if retry is not None:
        assert retry == ["test_v9_electroverse_overlay.py"] and set(retry).issubset(suites)
        assert request.get("priorQualification", {}).get("runId") == 46194185813
        suites = retry
    output = args.out
    output.mkdir(parents=True, exist_ok=True)
    reports = {}
    # Do not publish stdout/stderr. Test names are restricted identifiers.
    for suite in suites:
        if not re.fullmatch(r"test_[a-z0-9_]+\.py", suite) or not (ROOT / "tests" / suite).is_file():
            raise SystemExit("Invalid test suite")
        start = time.monotonic()
        result = {"suite": suite, "status": "NOT_RUN"}
        try:
            completed = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", suite, "-v"],
                                       cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=600)
            combined = completed.stdout + "\n" + completed.stderr
            counts = re.findall(r"^Ran ([0-9]+) tests? in ", combined, re.M)
            failures = re.findall(r"^(FAIL|ERROR): ([A-Za-z0-9_. ()-]{1,200})$", combined, re.M)
            skipped = re.findall(r"^OK \(skipped=([0-9]+)\)$", combined, re.M)
            count = int(counts[-1]) if counts else 0
            # Capture only allowlisted test frame coordinates and fixed Node
            # failure codes. No exception message or raw logs leave the runner.
            frames = [{"file": Path(path).name, "line": int(line), "function": name}
                      for path, line, name in re.findall(r'File "([^"\n]+\.py)", line ([0-9]+), in ([A-Za-z0-9_<>]+)', combined)
                      if Path(path).name in {"test_v9_electroverse_overlay.py", "electroverse_overlay.py", "electroverse.py", "electroverse_status.py"}]
            node_events = []
            allowed_codes = {"supplemental_location", "supplemental_owner", "supplemental_evidence",
                             "module_missing", "file_missing", "optional_provenance", "type_error", "syntax_error", "unclassified"}
            for line in combined.splitlines():
                if not line.startswith("TCC_OFFLINE_NODE_DIAGNOSTIC "):
                    continue
                try:
                    row = json.loads(line.split(" ", 1)[1])
                except ValueError:
                    continue
                if (isinstance(row, dict) and row.get("script") in {"build_electroverse_france_evse_overlay.mjs", "audit_electroverse_status_gate_postbuild.mjs"}
                        and type(row.get("exitCode")) is int and isinstance(row.get("codes"), list)
                        and all(isinstance(code, str) and code in allowed_codes for code in row["codes"])):
                    node_events.append({"script": row["script"], "exitCode": row["exitCode"], "codes": row["codes"]})
            result.update(frames=frames[-12:], nodeDiagnostics=node_events,
                          exitCode=completed.returncode, tests=count, skipped=int(skipped[-1]) if skipped else 0,
                          failures=[{"type": kind, "test": name} for kind, name in failures],
                          status="PASS" if completed.returncode == 0 and count > 0 and not skipped else "FAIL_OR_PARTIAL")
        except subprocess.TimeoutExpired:
            result["status"] = "TIMEOUT"
        result["elapsedSeconds"] = round(time.monotonic() - start, 2)
        reports[suite] = result
        print(json.dumps({k: v for k, v in result.items() if k != "failures"}), flush=True)
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, text=True)
    summary = {"schemaVersion": 1, "mode": "offline_only", "headSha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "networkIsolated": True, "sourceRun": request["sourceRun"], "technicalVerifiedUnchanged": 112,
               "acceptedNonblocking": request["acceptedNonblocking"], "supplierCalls": 0,
               "priorQualification": request.get("priorQualification"),
               "sources": [{"sourceId": source, "suites": names,
                            "status": ("TARGETED_RETRY_PASS" if all(reports[name]["status"] == "PASS" for name in suites if name in names) else "FAIL_OR_PARTIAL") if retry else
                                      ("PASS" if all(reports[name]["status"] == "PASS" for name in names + request["sharedSuites"]) else "FAIL_OR_PARTIAL")}
                           for source, names in request["sources"].items() if not retry or any(name in suites for name in names)],
               "suites": list(reports.values()), "trackedCheckoutUnchanged": not dirty,
               "limitations": ["Fixture success is not a live transfer or tariff admission", "External quota, access and source evidence blockers remain open"]}
    (output / "qualification.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    if dirty or any(r["status"] != "PASS" for r in reports.values()):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
