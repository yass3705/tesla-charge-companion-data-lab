#!/usr/bin/env python3
"""BFC-only evidence roll-up from the six same-run daily official collections.

No provider access, no tariff compilation, no copied data exposed as a new
collection. Any missing/failed/ambiguous source is explicitly held for review.
"""
import argparse,json,os,tempfile
from datetime import datetime,timezone
from pathlib import Path
from scripts.v9_global_closure import gh,REPO_ID
from scripts.v9_electroverse_cycle_history import all_items
from scripts import v9_fixed_core_scheduled as f
from v9_rebuild.orchestrator import read_sources
from v9_rebuild.operator_evidence import validate
SOURCES=("sdey","siceco_cotedor","sieeen_nievre","tde90_belfort","syded_doubs","sied70")
WORKFLOW=425938005
TITLE="V9 scheduled collections"
def date(value):
    return datetime.fromisoformat(value.replace("Z","+00:00"))
def check(run,output,get=gh):
    if (run["workflow_id"]!=WORKFLOW or run["head_branch"]!="main" or run["event"]!="schedule"
        or run["repository"]["id"]!=REPO_ID or run["run_attempt"]!=1 or
        run["display_title"]!=TITLE or run["path"]!=".github/workflows/v9-scheduled.yml"):
        raise ValueError("bfc_current_run_identity")
    registry={x["id"]:x for x in read_sources()}
    jobs=all_items(get,f"actions/runs/{run['id']}/jobs?per_page=100","jobs")
    arts=all_items(get,f"actions/runs/{run['id']}/artifacts?per_page=100","artifacts")
    rows=[]
    with tempfile.TemporaryDirectory() as td:
        for operator in SOURCES:
            sid="FR:"+operator;spec=registry[sid];slug="FR_"+operator
            row={"source":sid,"status":"held","reason":"source_validation_failed"}
            try:
                expected="direct-evidence ("+sid+", "+slug+")"
                j=[j for j in jobs if j["name"]==expected]
                a=[a for a in arts if a["name"]==f.artifact_name(sid)]
                if len(j)!=1 or j[0]["run_id"]!=run["id"] or j[0]["head_sha"]!=run["head_sha"]:
                    raise ValueError("bfc_source_job_identity")
                j=j[0];row["jobId"]=j["id"]
                if j["status"]!="completed" or j["conclusion"]!="success":
                    row["reason"]="source_job_not_success";rows.append(row);continue
                step=[s for s in j["steps"] if s["name"]=="Retain validated source package"]
                if len(step)!=1 or step[0]["status"]!="completed" or step[0]["conclusion"]!="success":
                    raise ValueError("bfc_source_upload")
                if len(a)!=1 or a[0]["expired"]:raise ValueError("bfc_source_archive_identity")
                a=a[0];o=a["workflow_run"]
                if (o["id"],o["head_sha"],o["head_branch"],o["repository_id"])!=(run["id"],run["head_sha"],"main",REPO_ID):
                    raise ValueError("bfc_source_archive_origin")
                parent=Path(td)/slug
                proof=f.restore((run,j,a),parent,spec,get)
                p=parent/"objects"/slug/proof["artifactSetSha256"]/spec["output_file"]
                payload=validate(p,f.ROOT/spec["manifest"])
                when=date(payload["generatedAt"]);started=date(j["started_at"]);completed=date(j["completed_at"])
                if not started<=when<=completed or payload["publicationStatus"]!="candidate_validated_source":
                    raise ValueError("bfc_source_observation_time_or_scope")
                row={"source":sid,"status":"verified_independent_source","jobId":j["id"],"artifactId":a["id"],
                     "artifactSetSha256":proof["artifactSetSha256"],"zipSha256":a["digest"],"generatedAt":payload["generatedAt"],
                     "tariffFingerprint":payload["sourceEvidence"]["relevantTariffFingerprintSha256"],
                     "publication":False}
            except (ValueError,KeyError,TypeError,OSError) as exc:
                # Do not persist provider body, path, arbitrary error text.
                if isinstance(exc,ValueError) and str(exc).startswith("bfc_"):row["reason"]=str(exc)
            rows.append(row)
    report={"schemaVersion":1,"runId":run["id"],"head":run["head_sha"],"providerCalls":0,
            "publication":False,"checkedAt":datetime.now(timezone.utc).isoformat(),"results":rows}
    Path(output).parent.mkdir(parents=True,exist_ok=True)
    Path(output).write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    return report
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    if (os.environ["GITHUB_REF"]!="refs/heads/main" or os.environ["GITHUB_EVENT_NAME"]!="schedule" or
        event.get("schedule")!="53 8 * * *" or os.environ["GITHUB_RUN_ATTEMPT"]!="1"):
        raise ValueError("bfc_only_same_daily_schedule")
    run=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    if run["head_sha"]!=os.environ["GITHUB_SHA"]:raise ValueError("bfc_current_head")
    r=check(run,a.out)
    print(json.dumps({"verified":sum(x["status"]=="verified_independent_source" for x in r["results"]),"total":len(SOURCES),"providerCalls":0,"publication":False}))
    if any(x["status"]!="verified_independent_source" for x in r["results"]):
        raise SystemExit(2)
if __name__=="__main__":main()
