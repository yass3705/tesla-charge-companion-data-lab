#!/usr/bin/env python3
"""Read-only inventory of scheduled evidence and remaining cadence candidates."""
import argparse,json,re,sys,tempfile,subprocess
from pathlib import Path
from collections import Counter
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,pages,check_zip,sha,write,REPO_ID
from scripts.verify_v9_source_handoff import verify_files,VALIDATORS
from scripts.check_v9_neutralized_main import wave_plans
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"renewal-audit-after-dependencies.json").read_bytes())
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True)
def load(t):return yaml.load(t,Loader=yaml.BaseLoader)
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    workflow=git("show",p["main"]+":.github/workflows/v9-scheduled.yml")
    assert workflow==(D/"v9-scheduled-wave-4-dependencies.yml.reviewed").read_text()
    cfg=load(workflow);active={r["source"]:"53 8 * * *" for r in cfg["jobs"]["direct-evidence"]["strategy"]["matrix"]["include"]}
    active.update({"GL:fx":"37 3 * * *","FR:ionity_direct_family":"37 3 * * *","ES:reve_stream":"27 * * * *"})
    for n in ("proposed-cadences.json","wave-2-cadences.json","wave-3-cadences.json","wave-4-cadences.json"):
        for r in json.loads((D/n).read_bytes())["sources"]:active[r["source"]]=" / ".join(r["cronUtc"])
    reg=json.loads((ROOT/"v9_rebuild/sources.json").read_bytes())["sources"];by={s["id"]:s for s in reg}
    assert len(reg)==len(by)==135 and set(active)<=set(by)
    archive="migration/v9/main-workflow-backup-20261026/"
    names=set(git("ls-tree","-r","--name-only",p["main"],archive).splitlines())
    cron=re.compile(r"""cron:\s*['"]([^'"]+)['"]""")
    observed={}
    special={"ES:reve_stream":"reve","FR:electric55_chain":"electric55-renewal","GL:fx":"fx"}
    for rid in sorted(p["knownRunIds"],reverse=True):
        run=gh("actions/runs/"+str(rid))
        assert run["repository"]["id"]==REPO_ID and run["head_branch"]=="main" and run["event"]=="schedule" and run["workflow_id"]==425938005
        for j in pages(f"actions/runs/{rid}/jobs?filter=all","jobs"):
            if j["conclusion"]=="skipped":continue
            match=re.match(r"^(?:direct-evidence|reviewed-renewal|collect) \(([A-Za-z0-9_:]+)(?:,|\))",j["name"])
            source=match.group(1) if match else next((s for s,n in special.items() if n==j["name"]),None)
            if source not in active or source in observed:continue
            observed[source]={"source":source,"runId":rid,"jobId":j["id"],"head":run["head_sha"],"conclusion":j["conclusion"],"jobName":j["name"]}
    results=[];cache={}
    for s,record in sorted(observed.items()):
        r=dict(record)
        if r["conclusion"]!="success":r["status"]="scheduled_job_failed"
        elif s in p["correctedSources"] and r["head"]!=p["main"]:r["status"]="awaiting_corrected_schedule"
        elif s in {"ES:reve_stream","FR:electric55_chain","GL:fx","FR:electra_platform"}:r["status"]="special_generation_or_parent_audit_required"
        elif s not in VALIDATORS:r["status"]="no_standard_validator"
        else:
            try:
                rid=r["runId"]
                if rid not in cache:cache[rid]=pages(f"actions/runs/{rid}/artifacts","artifacts")
                aa=[a for a in cache[rid] if a["name"]=="tcc-v9-collection-"+s.replace(":","_")]
                if len(aa)!=1:raise ValueError("unique_collection_artifact_missing")
                a=aa[0];origin=a["workflow_run"]
                if a["expired"] or origin["id"]!=rid or origin["head_sha"]!=r["head"] or origin["head_branch"]!="main" or origin["repository_id"]!=REPO_ID:raise ValueError("artifact_origin")
                if a["size_in_bytes"]>100_000_000:r["status"]="large_artifact_deferred";r["artifactId"]=a["id"]
                else:
                    raw=gh(f"actions/artifacts/{a['id']}/zip",binary=True)
                    if len(raw)!=a["size_in_bytes"]:raise ValueError("artifact_size")
                    digest=a["digest"].removeprefix("sha256:")
                    with check_zip(raw,digest) as z,tempfile.TemporaryDirectory() as t:
                        folder=Path(t);z.extractall(folder)
                        state,set_sha,files=verify_files(folder,s)
                        if set(z.namelist())!={"manifest.json",*((state.relative_to(folder)/f["path"]).as_posix() for f in files)}:raise ValueError("artifact_entries")
                        r.update(status="latest_known_scheduled_artifact_verified",artifactId=a["id"],artifactZipSha256=digest,artifactZipBytes=len(raw),artifactSetSha256=set_sha,fileCount=len(files))
            except Exception as e:
                r["status"]="artifact_validation_pending";r["exceptionType"]=type(e).__name__
                if str(e) in {"unique_collection_artifact_missing","artifact_origin","artifact_size","artifact_entries"}:r["rule"]=str(e)
        results.append(r)
    idx={r["source"]:r for r in results}
    rows=[]
    for s in sorted(reg,key=lambda v:v["id"]):
        sid=s["id"];cs=[];paths=[]
        for w in s.get("legacy_workflows",[]):
            path=archive+Path(w).name
            if path in names:
                paths.append(path);cs.extend(cron.findall(git("show",p["main"]+":"+path)))
        receipt=None
        if s.get("evidence") and (ROOT/s["evidence"]).is_file():
            try:
                d=json.loads((ROOT/s["evidence"]).read_bytes())
                if d.get("sourceId")==sid and d.get("technicalValidation")=="PASS":
                    receipt={k:d.get(k) for k in ("runId","runHeadSha","artifactId","acquisitionKind","technicalValidation")}
            except (ValueError,OSError):pass
        state=("scheduled" if sid in active else "historical_cadence_review_required" if cs and receipt else "no_eligible_receipt_or_cadence_proven")
        if sid=="GL:tesla_mac":state="external_mac_unchanged"
        if sid=="NL:ubitricity_pcpr" or sid=="NL:ubitricity_payg":state="legacy_method_unavailable"
        rows.append({"source":sid,"module":s["module"],"transfer":s.get("github_handoff"),"acquisitionScope":s.get("acquisition_scope"),"hasDeclaredSecret":bool(s.get("secret_names")),"historicalCronUtc":list(dict.fromkeys(cs)),"historicalWorkflows":paths,"installedCronUtc":active.get(sid),"state":state,"receipt":receipt,"latestKnownScheduled":idx.get(sid,{"status":"not_observed_in_pinned_runs"}),"nextCandidateReview":sid in p["potentialNext"]})
    write(out/"registry-renewal-audit.json",{"main":p["main"],"rows":rows,"knownRunIds":p["knownRunIds"],"note":"No first-ever claim. No new cadence eligibility inferred from receipt alone."})
    summary={"main":p["main"],"registry":len(rows),"installed":len(active),"notInstalled":len(rows)-len(active),"observed":len(results),"scheduledOutcomes":dict(Counter(r["status"] for r in results)),"candidateReview":[r for r in rows if r["nextCandidateReview"]],"supplierCalls":0,"publication":False}
    write(out/"summary.json",summary);print(json.dumps(summary,ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)
