#!/usr/bin/env python3
"""Read-only proof of a narrowly scoped scheduled dependency correction."""
import json,sys,subprocess,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_g2_final_six_batch import archive,need,sha
from scripts.verify_v9_source_handoff import verify_files
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"wave-4-dependency-correction.json").read_bytes())
old=(D/"v9-scheduled-wave-4.yml.reviewed").read_text()
new=(ROOT/p["reviewedWorkflow"]).read_text()
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True)
need(git("show",p["base"]+":.github/workflows/v9-scheduled.yml")==old,"base_bytes")
a,b=(yaml.load(x,Loader=yaml.BaseLoader) for x in (old,new))
need({k:v for k,v in a.items() if k!="jobs"}=={k:v for k,v in b.items() if k!="jobs"},"workflow_metadata")
need({k:v for k,v in a["jobs"].items() if k!="direct-evidence"}=={k:v for k,v in b["jobs"].items() if k!="direct-evidence"},"other_jobs")
x,y=a["jobs"]["direct-evidence"],b["jobs"]["direct-evidence"]
need({k:v for k,v in x.items() if k not in ("strategy","steps")}=={k:v for k,v in y.items() if k not in ("strategy","steps")},"job_contract")
ids={r["source"]:r for r in p["sources"]}
need(len(ids)==4,"source_count")
want=json.loads(json.dumps(x["strategy"]))
for r in want["matrix"]["include"]:
    if r["source"] in ids:
        s=ids[r["source"]];need(r["ref"]==s["previousCode"],"old_pin");r["ref"]=s["scheduledCode"]
need(want==y["strategy"],"matrix_only_four_pins")
steps=y["steps"];oldsteps=x["steps"]
need(steps[0]==oldsteps[0] and steps[-2:]==oldsteps[-2:],"checkout_and_upload")
need(len(steps)==len(oldsteps)+5,"step_count")
all_cond=" || ".join("matrix.source == '"+s+"'" for s in ids)
sel_cond=" || ".join("matrix.source == '"+s+"'" for s in ids if ids[s]["dependency"]=="selenium")
none_cond=" && ".join("matrix.source != '"+s+"'" for s in ids)
need(steps[1]=={"uses":"actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","if":all_cond,"with":{"python-version":"3.11"}},"python")
need(steps[2]=={"uses":"actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020","if":all_cond,"with":{"node-version":"22"}},"node")
need(steps[3]["if"]=="matrix.source == 'FR:evadea_official'" and steps[4]["if"]==sel_cond,"dependency_routing")
need(steps[3]["run"].strip()=="sudo apt-get update -qq && sudo apt-get install -y -qq tesseract-ocr tesseract-ocr-fra\ntesseract --list-langs | grep -Fx fra\ntesseract --list-langs | grep -Fx eng","ocr")
need(steps[4]["run"].strip()=='python -m pip install --disable-pip-version-check -q selenium\npython -c "import selenium; print(selenium.__version__)"\ngoogle-chrome --version',"selenium")
need(steps[5]["if"]==all_cond and steps[5]["env"]=={"SOURCE_ID":"${{ matrix.source }}","PYTHONPATH":"${{ github.workspace }}/scripts:${{ github.workspace }}"} and steps[5]["run"]=='python -m v9_rebuild.orchestrator --source "$SOURCE_ID" --out "$RUNNER_TEMP/v9" --workers 1 --attempts 1',"corrected_collect")
need(steps[6]=={**oldsteps[1],"if":none_cond},"unaffected_collect")
need(not any(s in new for s in ("contents: write","git push","workflow_run:","repository_dispatch:","pull_request_target:")),"no_new_write_trigger")
reg=json.loads(git("show",p["runHead"]+":v9_rebuild/sources.json"))["sources"]
result=[]
for r in p["sources"]:
    need(r["scheduledCode"]==p["runHead"] and next(s for s in reg if s["id"]==r["source"])["secret_names"]==[],"source_pin")
    with archive(p["runId"],p["runHead"],r["artifactId"],r["sha256"],r["bytes"]) as z:
        with tempfile.TemporaryDirectory() as t:
            out=Path(t);z.extractall(out)
            state,digest,files=verify_files(out,r["source"])
            need(digest==r["artifactSetSha256"] and len(files)==r["fileCount"],"set")
            need(sha((state/r["path"]).read_bytes())==r["payloadSha256"],"payload")
            d=json.loads((state/r["path"]).read_bytes())
            need(d["operator"]==r["operator"] and d["country"]==r["country"],"identity")
            need(set(z.namelist())=={"manifest.json",*((state.relative_to(out)/f["path"]).as_posix() for f in files)},"entries")
            result.append({"source":r["source"],"status":"PASS","artifactId":r["artifactId"],"files":len(files)})
print(json.dumps({"status":"PASS","base":p["base"],"preservedSchedules":len(a["on"]["schedule"]),"preservedOtherJobs":len(a["jobs"])-1,"correctedSources":result,"supplierCalls":0,"mainChanged":False,"publication":False}))
