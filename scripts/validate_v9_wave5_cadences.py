#!/usr/bin/env python3
"""Qualify wave 5 using exact existing receipts and historic schedule routes."""
import json,re,subprocess,tempfile,sys
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.verify_v9_source_handoff import VALIDATORS
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"wave-5-cadences.json").read_bytes())
receipt=json.loads((D/"g2-renewal-audit-46323914905.json").read_bytes())
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True)
def load(t):return yaml.load(t,Loader=yaml.BaseLoader)
old=(D/"v9-scheduled-wave-4-dependencies.yml.reviewed").read_text();new=(D/"v9-scheduled-wave-5.yml.reviewed").read_text()
need(git("show",p["base"]+":.github/workflows/v9-scheduled.yml")==old,"base_bytes")
a,b=load(old),load(new)
need({k:v for k,v in a.items() if k not in ("on","jobs")}=={k:v for k,v in b.items() if k not in ("on","jobs")},"metadata")
need(a["on"]["workflow_dispatch"]==b["on"]["workflow_dispatch"] and set(a["on"])==set(b["on"]),"dispatch")
need({k:v for k,v in a["jobs"].items() if k!="reviewed-renewal"}=={k:v for k,v in b["jobs"].items() if k!="reviewed-renewal"},"other_jobs")
x,y=a["jobs"]["reviewed-renewal"],b["jobs"]["reviewed-renewal"]
need({k:v for k,v in x.items() if k not in ("if","strategy","steps")}=={k:v for k,v in y.items() if k not in ("if","strategy","steps")},"job_contract")
def routes(j):return {c:json.loads(v) for c,v in re.findall(r"\(github\.event\.schedule == '([^']+)' && '([^']+)'\)",j["strategy"]["matrix"]["include"])}
prior,after=routes(x),routes(y);expected=json.loads(json.dumps(prior));ids={r["source"] for r in p["sources"]}
need(len(ids)==8 and not ids & {r["source"] for v in prior.values() for r in v},"new_sources")
for s in p["sources"]:
    r={"source":s["source"],"slug":s["source"].replace(":","_"),"ref":s["verifiedCode"],"python":"python","python311":"yes","wave5":"yes"}
    if s["dependency"]!="selenium":r["toolchain"]="yes"
    if s["dependency"] in ("selenium","playwright"):r[s["dependency"]]="yes"
    expected.setdefault(s["cronUtc"][0],[]).append(r)
need(expected==after,"route_matrix")
need({k:v for k,v in x["strategy"].items() if k!="matrix"}=={k:v for k,v in y["strategy"].items() if k!="matrix"},"matrix_policy")
need(y["if"]==x["if"].split("contains(fromJSON(",1)[0]+"contains(fromJSON('"+json.dumps(list(expected),separators=(",",":"))+"'), github.event.schedule)","schedule_guard")
new_crons=[c for c in expected if c not in prior]
need(len(new_crons)==7 and b["on"]["schedule"]==a["on"]["schedule"]+[{"cron":c} for c in new_crons] and len({r["cron"] for r in b["on"]["schedule"]})==len(b["on"]["schedule"]),"crons")
xs,ys=x["steps"],y["steps"]
need(ys[:4]==xs[:4] and ys[-2:]==xs[-2:] and len(ys)==len(xs)+3,"preserved_steps")
need(ys[4]["if"]=="matrix.selenium == 'yes'" and ys[4]["run"]=="python -m pip install selenium==4.36.0","selenium")
need(ys[5]["if"]=="matrix.playwright == 'yes'" and ys[5]["run"].strip()=="python -m pip install --disable-pip-version-check -q playwright==1.55.0\npython -m playwright install --with-deps chromium","playwright")
need(ys[6]["if"]=="matrix.wave5 == 'yes'" and ys[6]["env"]=={"SOURCE_ID":"${{ matrix.source }}","PYTHONPATH":"${{ github.workspace }}/scripts:${{ github.workspace }}"} and ys[6]["run"]=='python -m v9_rebuild.orchestrator --source "$SOURCE_ID" --out "$RUNNER_TEMP/v9" --workers 1 --attempts 1',"collect")
need(ys[7]=={**xs[4],"if":"matrix.wave5 != 'yes'"},"old_collect")
need(not any(s in new for s in ("contents: write","git push","workflow_run:","repository_dispatch:","pull_request_target:")),"no_new_write_trigger")
with archive(receipt["runId"],receipt["headSha"],receipt["artifactId"],receipt["artifactZipSha256"],receipt["artifactZipBytes"]) as z:
    need(set(z.namelist())=={"registry-renewal-audit.json","summary.json"},"audit_entries")
    audited={r["source"]:r for r in json.loads(z.read("registry-renewal-audit.json"))["rows"]}
    need(len(audited)==135,"audit_scope")
results=[]
for s in p["sources"]:
    try:
        sid=s["source"];r0=audited[sid];need(r0["state"]=="historical_cadence_review_required" and r0["historicalCronUtc"]==s["cronUtc"],"audit_cron")
        arch=load(git("show",p["base"]+":"+s["archivedWorkflow"]))
        need(s["cronUtc"][0] in [r["cron"] for r in arch["on"]["schedule"]],"archived_cron")
        reg=json.loads(git("show",s["verifiedCode"]+":v9_rebuild/sources.json"))["sources"]
        need(next(r for r in reg if r["id"]==sid)["secret_names"]==[],"secret_dependency")
        run=gh("actions/runs/"+str(s["runId"]));job=gh("actions/jobs/"+str(s["jobId"]))
        need(run["head_sha"]==s["verifiedCode"] and run["repository"]["id"]==REPO_ID and job["run_id"]==s["runId"] and job["conclusion"]=="success","run_job")
        with tempfile.TemporaryDirectory() as t:
            stage=Path(t);r=restore_receipt(s["receipt"],stage)
            need(r["sourceId"]==sid and r["technicalValidation"]=="PASS" and r["jobConclusion"]=="success" and r["acquisitionKind"]=="source_execution" and r["runHeadSha"]==s["verifiedCode"] and r["artifactId"]==s["artifactId"],"source_receipt")
            need(sid in VALIDATORS,"validator")
            VALIDATORS[sid](stage)
        results.append({"source":sid,"status":"PASS","artifactId":s["artifactId"],"dependency":s["dependency"]})
    except Exception as e:
        results.append({"source":s["source"],"status":"blocked","exceptionType":type(e).__name__,"rule":str(e) if str(e) in ("audit_cron","archived_cron","secret_dependency","run_job","source_receipt","validator","receipt_origin","receipt_size","receipt_files","receipt_path","receipt_file_hash","receipt_set_hash") else "semantic_or_dependency_review"})
summary={"status":"PASS" if all(r["status"]=="PASS" for r in results) else "PARTIAL","base":p["base"],"preservedSchedules":len(a["on"]["schedule"]),"preservedOtherJobs":len(a["jobs"])-1,"newCrons":len(new_crons),"newSources":results,"supplierCalls":0,"publication":False,"mainChanged":False}
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True);(out/"result.json").write_text(json.dumps(summary,indent=2)+"\n");print(json.dumps(summary))
