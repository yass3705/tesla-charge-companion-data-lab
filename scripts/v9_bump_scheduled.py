#!/usr/bin/env python3
"""Bump weekly tariff renewal with bounded daily continuation, exact checkpoint transport."""
import argparse,hashlib,io,json,os,re,stat,subprocess,sys,zipfile
from datetime import datetime,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,write,sha
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_fixed_core_scheduled import WORKFLOW
from scripts.v9_verified_renewal_inputs import require,seal
from scripts.v9_global_parent_chains import err
from v9_rebuild.orchestrator import read_sources,safe_relative
from v9_rebuild import bump_tariffs
from scripts.v9_g2_bump_checkpoint_transport import export_bundle,restore_bundle,validate_state
SID="FR:bump_tariffs";JOB="bump-tariff-renewal";ART="tcc-v9-bump-renewal-state"
S=next(s for s in read_sources() if s["id"]==SID)
# Reviewed 24/12: this exact state holds no refusal or pause. It kept no
# inventory, so it can never be resumed; it is replaced once, not reset silently.
SUPERSEDED={"status":"checkpoint","runId":51610993207,"headSha":"df18cabea735fa48554ebebc6b2fdaadacda6bc5",
            "checkpointSha256":"dcd015511b66cb954f2e46a39c203d963454714c9703e12ba2bf496b7c751c5b",
            "failureKind":"checkpoint_binding_or_shape_review","notBefore":0}
def dt(s):return datetime.fromisoformat(s.replace("Z","+00:00"))
def identity(run):
    return run.get("workflow_id")==WORKFLOW and run.get("head_branch")=="main" and run.get("event")=="schedule" and run.get("repository",{}).get("id")==REPO_ID and run.get("run_attempt")==1
def latest(current,get=gh):
    require(identity(current),"bump_current_run")
    rows=all_items(get,"actions/artifacts?name="+ART+"&per_page=100","artifacts")
    hits=[a for a in rows if a["name"]==ART and a.get("workflow_run",{}).get("head_branch")=="main" and dt(a["created_at"])<=dt(current["created_at"])]
    hits.sort(key=lambda a:(dt(a["created_at"]),a["id"]),reverse=True)
    for a in hits:
        o=a["workflow_run"];run=get("actions/runs/"+str(o["id"]))
        if not identity(run):continue
        require(not a["expired"] and run["status"]=="completed" and run["run_number"]<current["run_number"] and run["head_sha"]==o["head_sha"] and o["repository_id"]==REPO_ID,"bump_prior_origin")
        jobs=all_items(get,f"actions/runs/{run['id']}/jobs?per_page=100","jobs")
        matches=[j for j in jobs if j["name"]==JOB]
        require(len(matches)==1,"bump_prior_job")
        j=matches[0];require(j["run_id"]==run["id"] and j["head_sha"]==run["head_sha"] and j["status"]=="completed" and j["conclusion"] in ("success","failure"),"bump_prior_job_provenance")
        return run,j,a
    return None
def restore(selected,out,get=gh):
    run,job,a=selected;raw=get("actions/artifacts/"+str(a["id"])+"/zip",binary=True)
    require(a["digest"]=="sha256:"+sha(raw) and a["size_in_bytes"]==len(raw),"bump_state_zip_sha")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=set(z.namelist());require(len(names)==len(z.namelist()) and z.testzip() is None and not any(stat.S_ISLNK(i.external_attr>>16) or i.is_dir() for i in z.infolist()),"bump_state_zip")
        require(names in ({"proof.json"},{"proof.json","checkpoint/manifest.json","checkpoint/checkpoint.json"}),"bump_state_entries")
        require(sum(i.file_size for i in z.infolist())<=105_000_000 and not out.exists(),"bump_state_size")
        for name in names:
            dest=out/safe_relative(name);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(name))
    p=json.loads((out/"proof.json").read_bytes())
    require(p["source"]==SID and p["runId"]==run["id"] and p["headSha"]==run["head_sha"] and p["status"] in ("complete","checkpoint","failed"),"bump_state_provenance")
    require(dt(p["generationStartedAt"])<=dt(run["created_at"]),"bump_generation_order")
    if p["status"]=="checkpoint":
        require(names=={"proof.json","checkpoint/manifest.json","checkpoint/checkpoint.json"},"bump_checkpoint_missing")
        d=restore_bundle(out/"checkpoint",out/"restored.json",p["checkpointManifestSha256"],run["id"],1,run["head_sha"],"live")
        cp,_=validate_state(out/"restored.json");require(d==p["checkpointSha256"] and cp["notBefore"]==p["notBefore"],"bump_checkpoint_binding")
    else:require(names=={"proof.json"},"unexpected_checkpoint")
    return p
def classify_failure(e,cp=None):
    raw=getattr(e,"bounded_bump_diagnostic",{})
    rows=[r for r in raw.get("contractDiagnostics",[]) if r.get("code")=="bump_request_failure"]
    statuses=sorted({n for n in raw.get("httpStatuses",[]) if type(n) is int and 100<=n<=599}|{r["httpStatus"] for r in rows if type(r.get("httpStatus")) is int})
    frames=[f for f in raw.get("frames",[]) if f.get("file") in {"bump_graphql_national_tariffs.py","bump_tcc_ready_france.py"}]
    lines={(f["file"],f["line"],f["function"]) for f in frames}
    # These frames are bound to unchanged pinned source bytes. Never parse
    # raw error message or provider response for proof.
    if any(n in (401,403) or 400<=n<500 and n!=429 for n in statuses): kind="provider_refused"; eligible=False
    elif any(r.get("reasonKind")=="graphql_error" for r in rows):kind="graphql_error_review";eligible=False
    elif 429 in statuses:kind="provider_rate_limited";eligible=bool(cp and cp["notBefore"]>0)
    elif cp and cp["notBefore"]>0:kind="unknown_pause_review";eligible=False
    elif ("bump_graphql_national_tariffs.py",443,"main") in lines:kind="tariff_units_incomplete";eligible=bool(cp)
    elif ("bump_graphql_national_tariffs.py",406,"main") in lines:kind="map_units_incomplete";eligible=bool(cp)
    elif any(f["file"]=="bump_graphql_national_tariffs.py" and f["function"] in {"__init__","phase"} for f in frames):kind="checkpoint_binding_or_shape_review";eligible=False
    elif ("bump_tcc_ready_france.py",192,"main") in lines:kind="tariff_wording_review";eligible=False
    elif statuses and all(n>=500 for n in statuses):kind="transient_http";eligible=True
    else:kind="unclassified_failure_review";eligible=False
    return {"failureKind":kind,"resumeEligible":eligible,"httpStatuses":statuses,"contractDiagnostics":rows,
            "supplierFrames":frames,"rawLogsStored":False}
def decide(current,prior):
    now=dt(current["created_at"]);weekly=now.weekday()==2
    if prior and prior["status"] in ("failed","checkpoint"):
        if SUPERSEDED.items()<=prior.items():return "fresh"
        if prior.get("resumeEligible") is not True:return "skip_review_hold"
    if prior and prior["status"]=="checkpoint" and now.timestamp()<prior["notBefore"]:return "skip_cooldown"
    if prior:
        age=now-dt(prior["generationStartedAt"])
        require(age.total_seconds()>=0,"bump_history_future")
        if prior["status"] in ("checkpoint","failed") and age<=timedelta(days=2):return "resume" if prior["status"]=="checkpoint" else "retry"
        if prior["status"]=="complete" and age<timedelta(days=5):return "skip_recent_complete"
    return "fresh" if weekly else "skip_nonweekly"
def advance(out,current,prior=None,restored=None,*,runner=subprocess.run):
    require(not out.exists(),"bump_new_work")
    out.mkdir();mode=decide(current,prior);proof={"source":SID,"runId":current["id"],"headSha":current["head_sha"],"mode":mode,"publication":False}
    if mode=="skip_review_hold":return {**proof,"status":"held","reason":"previous_failure_requires_review"}
    if mode.startswith("skip"):return {**proof,"status":"skipped"}
    state=out/"state";state.mkdir()
    start=prior["generationStartedAt"] if mode in ("resume","retry") else current["created_at"]
    proof.update(generationStartedAt=start,status="failed")
    cp=out/"checkpoint.json";digest=None
    if mode=="resume":
        require(restored is not None and restored.is_file(),"bump_resume_missing")
        cp.write_bytes(restored.read_bytes());digest=sha(cp.read_bytes());require(digest==prior["checkpointSha256"],"bump_resume_sha")
    collection=out/"collection";collection.mkdir();stage=collection/"staged"
    def safe_runner(command,**kw):
        env=dict(kw.pop("env",os.environ));env={k:v for k,v in env.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
        return runner(command,env=env,**kw)
    try:
        bump_tariffs.run(stage,checkpoint=cp,checkpoint_sha256=digest,runner=safe_runner)
        p=bump_tariffs.validate_output(stage)
        row=seal(collection,S,stage,parent_sha=None)
        proof.update(status="complete",artifactSetSha256=row["artifact_set_sha256"],counts=p["tcc"]["counts"])
    except Exception as e:
        proof.update(**err(e))
        if cp.is_file():
            d=export_bundle(cp,state/"checkpoint",current["id"],1,current["head_sha"],"live")
            q,_=validate_state(cp)
            proof.update(status="checkpoint",checkpointManifestSha256=d,checkpointSha256=sha(cp.read_bytes()),notBefore=q["notBefore"])
            proof.update(**classify_failure(e,q))
        else:
            proof.update(**classify_failure(e))
    write(state/"proof.json",proof)
    return proof
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule" and os.environ.get("SLOT")=="41 7 * * *","bump_schedule_only")
    require(not a.out.exists() and a.out.resolve()!=ROOT and ROOT not in a.out.resolve().parents,"new_workdir")
    current=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"]);require(identity(current) and current["head_sha"]==os.environ["GITHUB_SHA"],"bump_current_origin")
    a.out.mkdir();selection=latest(current);prior=None
    if selection:prior=restore(selection,a.out/"prior")
    result=advance(a.out/"result",current,prior,a.out/"prior/restored.json" if prior else None)
    write(a.out/"result.json",result)
    print("Bump scheduled renewal:",result["status"],result.get("failureKind",result.get("mode")))
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:print("status="+result["status"],file=f)
if __name__=="__main__":main()
