#!/usr/bin/env python3
"""Read-only exact wave-4 routing and E55C parent contract qualification."""
import json
import re
import subprocess
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/v9-rebuild/evidence/renewal-20261128"
plan = json.loads((D / "wave-4-cadences.json").read_bytes())
source, = plan["sources"]
old_text = (D / "v9-scheduled-wave-3.yml.reviewed").read_text()
new_text = (D / "v9-scheduled-wave-4.yml.reviewed").read_text()
def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,text=True)
def load(text):
    return yaml.load(text,Loader=yaml.BaseLoader)
old,new = load(old_text),load(new_text)
assert git("show",plan["base"]+":.github/workflows/v9-scheduled.yml") == old_text
assert set(new) == set(old)
assert {k:v for k,v in new.items() if k not in {"on","jobs","run-name"}} == {k:v for k,v in old.items() if k not in {"on","jobs","run-name"}}
assert new["run-name"] == "${{ github.event.schedule == '17 9 * * *' && 'V9 Electric 55 renewal' || (" + old["run-name"][4:-3].strip() + ") }}"
assert new["on"]["workflow_dispatch"] == old["on"]["workflow_dispatch"]
assert new["on"]["schedule"] == old["on"]["schedule"] + [{"cron":"17 9 * * *"}]
assert len({r["cron"] for r in new["on"]["schedule"]}) == len(new["on"]["schedule"])
assert {k:v for k,v in new["jobs"].items() if k!="electric55-renewal"} == old["jobs"]
job=new["jobs"]["electric55-renewal"]
assert job["if"] == "github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '17 9 * * *'"
assert job["permissions"] == {"contents":"read","actions":"read"} and new["permissions"] == {"contents":"read"}
assert job["timeout-minutes"]=="45" and job["runs-on"]=="ubuntu-24.04"
steps=job["steps"]
assert len(steps)==8
assert steps[0]["with"]=={"ref":source["scheduledCode"],"persist-credentials":"false"}
assert steps[1]["with"]=={"python-version":"3.11"}
assert steps[2]["env"]=={"GH_TOKEN":"${{ github.token }}"}
assert steps[2]["shell"]=="bash" and "set -euo pipefail" in steps[2]["run"]
assert 'python scripts/restore_v9_electric55_latest.py --run-id "$GITHUB_RUN_ID" "$RUNNER_TEMP/v9/input_state"' in steps[2]["run"]
assert steps[3]["run"]=='python -m v9_rebuild.orchestrator --source FR:electric55_chain --out "$RUNNER_TEMP/v9" --workers 1 --attempts 1'
assert "digest(previous / FINAL) == proof" in steps[4]["run"] and "digest(state / PRIOR)" in steps[4]["run"]
assert steps[5]["with"]["name"]=="tcc-v9-collection-FR_electric55_chain" and "input_state" not in steps[5]["with"]["path"]
assert steps[6]["if"]=="always()" and steps[6]["with"]["name"]=="tcc-v9-e55c-parent-proof"
assert steps[7]["if"]=="failure()" and steps[7]["with"]["name"]=="tcc-v9-failure-FR_electric55_chain"
assert all("env" not in s for s in steps if s!=steps[2])
assert all(s["with"]["retention-days"]=="30" for s in steps[5:])
assert not any(x in new_text for x in ("contents: write","git push","workflow_run:","repository_dispatch:","pull_request_target:"))
archive=load(git("show",plan["base"]+":"+source["archivedWorkflow"]))
assert {"cron":"17 9 * * *"} in archive["on"]["schedule"]
receipt=json.loads((ROOT/source["receipt"]).read_bytes())
assert receipt["sourceId"]==source["source"] and receipt["runHeadSha"]==source["verifiedCode"]
assert receipt["technicalValidation"]=="PASS" and receipt["jobConclusion"]=="success" and receipt["artifactId"]==source["initialSeedArtifact"]
assert re.fullmatch(r"[a-f0-9]{64}",receipt["artifactZipSha256"])
offline=json.loads((ROOT/source["offlineRestoreReceipt"]).read_bytes())
assert offline["conclusion"]=="success" and offline["zipValidation"]=="PASS" and offline["realSeedArtifact"]==receipt["artifactId"]
for p in ("scripts/restore_v9_electric55_latest.py","scripts/restore_v9_reviewed_seeds.py","v9_rebuild/electric55_chain.py","v9_rebuild/orchestrator.py","tests/test_v9_electric55_latest.py"):
    assert git("show",source["scheduledCode"]+":"+p)==(ROOT/p).read_text()
registry=json.loads(git("show",source["scheduledCode"]+":v9_rebuild/sources.json"))
spec=next(s for s in registry["sources"] if s["id"]==source["source"])
assert spec["module"]=="electric55_chain" and spec["secret_names"]==[]
print(json.dumps({"status":"PASS","base":plan["base"],"newSources":1,"preservedJobs":len(old["jobs"]),"preservedSchedules":len(old["on"]["schedule"]),"newCron":"17 9 * * *","code":source["scheduledCode"],"supplierRequests":0},sort_keys=True))
