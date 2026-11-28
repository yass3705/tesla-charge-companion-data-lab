#!/usr/bin/env python3
"""Offline review of three new historical schedules. No supplier requests."""
import json
import re
import subprocess
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/v9-rebuild/evidence/renewal-20261128/"
plan = json.loads((D / "wave-3-cadences.json").read_text())
old_text = (D / "v9-scheduled-wave-2.yml.reviewed").read_text()
new_text = (D / "v9-scheduled-wave-3.yml.reviewed").read_text()
def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)
def load(text):
    return yaml.load(text, Loader=yaml.BaseLoader)
old = load(old_text)
new = load(new_text)
assert git("show", plan["base"] + ":.github/workflows/v9-scheduled.yml") == old_text
assert set(new) == set(old)
assert {k:v for k,v in new.items() if k not in {"on","jobs"}} == {k:v for k,v in old.items() if k not in {"on","jobs"}}
assert set(new["on"]) == {"schedule","workflow_dispatch"}
assert new["on"]["workflow_dispatch"] == old["on"]["workflow_dispatch"]
assert new["on"]["schedule"] == old["on"]["schedule"] + [{"cron":s["cronUtc"][0]} for s in plan["sources"]]
assert len({s["cron"] for s in new["on"]["schedule"]}) == len(new["on"]["schedule"])
assert {k:v for k,v in new["jobs"].items() if k != "reviewed-renewal"} == {k:v for k,v in old["jobs"].items() if k != "reviewed-renewal"}
job = new["jobs"]["reviewed-renewal"]
prior = old["jobs"]["reviewed-renewal"]
assert {k:v for k,v in job.items() if k not in {"if","strategy","steps"}} == {k:v for k,v in prior.items() if k not in {"if","strategy","steps"}}
assert job["if"].startswith("github.ref == 'refs/heads/main' && github.event_name == 'schedule' && ")
def routes(j):
    expression = j["strategy"]["matrix"]["include"]
    return {cron:json.loads(payload) for cron,payload in re.findall(r"\(github\.event\.schedule == '([^']+)' && '([^']+)'\)",expression)}
before, after = routes(prior), routes(job)
assert len(before)==13 and len(after)==16
assert all(after[c] == rows for c,rows in before.items())
assert set(after)-set(before) == {s["cronUtc"][0] for s in plan["sources"]}
guard = json.loads(job["if"].split("fromJSON('",1)[1].split("')",1)[0])
assert set(guard)==set(after) and len(guard)==len(after)
for s in plan["sources"]:
    c=s["cronUtc"][0]
    row=after[c]
    expected={"source":s["source"],"slug":s["source"].replace(":","_"),"ref":s["verifiedCode"],"python":"python","python311":"yes"}
    if s.get("poppler"): expected["poppler"]="yes"
    assert row == [expected]
    arch=load(git("show",plan["base"]+":"+s["archivedWorkflow"]))
    assert c in [a["cron"] for a in arch["on"]["schedule"]]
    registry=json.loads(git("show",s["verifiedCode"]+":v9_rebuild/sources.json"))
    source=next(a for a in registry["sources"] if a["id"]==s["source"])
    assert source["secret_names"]==[]
    receipt=json.loads((ROOT/s["receipt"]).read_text())
    assert receipt["technicalValidation"]=="PASS" and receipt["jobConclusion"]=="success" and receipt["runHeadSha"]==s["verifiedCode"] and receipt["sourceId"]==s["source"]
    assert re.fullmatch(r"[a-f0-9]{64}",receipt["artifactZipSha256"])
steps=job["steps"]
assert len(steps)==len(prior["steps"])+1
assert steps[0]==prior["steps"][0] and steps[0]["with"]["persist-credentials"]=="false"
assert steps[1]["if"]=="matrix.toolchain == 'yes' || matrix.python311 == 'yes'" and steps[1]["with"]["python-version"]=="3.11"
assert steps[2]==prior["steps"][2]
assert steps[3]["if"]=="matrix.poppler == 'yes'" and steps[3]["run"]=="command -v pdftotext >/dev/null || (sudo apt-get update -qq && sudo apt-get install -y -qq poppler-utils)"
assert steps[4:]==prior["steps"][3:]
assert new["permissions"]=={"contents":"read"}
assert not any(x in new_text for x in ("contents: write","git push","workflow_run:","repository_dispatch:","pull_request_target:"))
print(json.dumps({"status":"PASS","base":plan["base"],"newSources":len(plan["sources"]),"historicalRoutesPreserved":len(before),"allReviewedRoutes":len(after),"supplierRequests":0},sort_keys=True))
