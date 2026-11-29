#!/usr/bin/env python3
"""Read-only, network-isolated targeted diagnostic qualification."""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--host-netns", required=True)
    args = p.parse_args()
    assert os.readlink("/proc/self/ns/net") != args.host_netns
    assert all(row.split()[0] == "lo" for row in Path("/proc/net/route").read_text().splitlines()[1:] if row.strip())
    request = json.loads((ROOT / "migration/v9/g2-bump-export-qualification-request.json").read_text())
    registry = json.loads((ROOT / "v9_rebuild/sources.json").read_text())["sources"]
    assert request["technicalVerified"] == 122 and len(registry) == 135
    assert sum(row["github_handoff"] != "unverified" for row in registry) == 122
    suites = ["test_v9_bump_export_independent.py","test_v9_bump_checkpoint.py","test_v9_bump_checkpoint_transport.py","test_v9_bump_tariffs.py","test_v9_residual_wrapper_diagnostics.py"]
    assert request["suites"] == suites
    assert request["sources"] == ["FR:bump_tariffs"]
    reports = []
    for suite in suites:
        start = time.monotonic()
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", suite, "-v"], cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=600)
        combined = result.stdout + "\n" + result.stderr
        counts = re.findall(r"^Ran ([0-9]+) tests? in ", combined, re.M)
        failures = re.findall(r"^(FAIL|ERROR): ([A-Za-z0-9_. ()-]{1,200})$", combined, re.M)
        skips = re.findall(r"^OK \(skipped=([0-9]+)\)$", combined, re.M)
        count = int(counts[-1]) if counts else 0
        status = "PASS" if result.returncode == 0 and count > 0 and not skips else "FAIL_OR_PARTIAL"
        reports.append({"suite":suite,"tests":count,"status":status,"skipped":int(skips[-1]) if skips else 0,"exitCode":result.returncode,"failures":[{"kind":k,"test":n} for k,n in failures],"elapsedSeconds":round(time.monotonic()-start,2)})
    args.out.mkdir(parents=True,exist_ok=True)
    subprocess.run([sys.executable,"scripts/v9_g2_bump_archive_shape_audit.py","--out",str(args.out/"archive-shapes.json")],cwd=ROOT,check=True,timeout=120)
    subprocess.run([sys.executable,"scripts/public_safety_check.py",str(args.out)],cwd=ROOT,check=True,timeout=60)
    dirty = subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=ROOT,text=True)
    summary = {"schemaVersion":1,"headSha":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),"networkIsolated":True,"supplierCalls":0,"technicalVerifiedUnchanged":122,"blockingUnchanged":11,"sources":request["sources"],"suites":reports,"trackedCheckoutUnchanged":not dirty,"publication":False}
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"qualification.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
    print(json.dumps(summary))
    if dirty or any(r["status"] != "PASS" for r in reports):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
