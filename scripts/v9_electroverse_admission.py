#!/usr/bin/env python3
"""Offline admission only after durable exact same-run provider state."""
import argparse,hashlib,io,json,os,shutil,stat,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID
from scripts.v9_verified_renewal_inputs import require,verified_state
from scripts.v9_electroverse_cycle import S,FULL,DAILY,STATUS,OVERLAY,overlay_step,write
from scripts import v9_electroverse_cycle_history as hist
from scripts import v9_electroverse_status_history as sh
from scripts.v9_electroverse_scheduled import WORKFLOW,STATUS_JOB,STATUS_ARTIFACT,request,optional_previous,clean_runner
from v9_rebuild.orchestrator import artifact_digest
from v9_rebuild import electroverse as ev
def locate(current,jobname,artifact_names,get=gh):
    require(hist.identity(current,WORKFLOW,REPO_ID),"admission_current_identity")
    rid=current["id"];jobs=hist.all_items(get,f"actions/runs/{rid}/jobs?per_page=100","jobs")
    js=[j for j in jobs if j["name"]==jobname]
    require(len(js)==1,"admission_job_identity")
    j=js[0];require(j["run_id"]==rid and j["head_sha"]==current["head_sha"] and j["status"]=="completed" and j["conclusion"]=="success","admission_producer")
    data=hist.all_items(get,f"actions/runs/{rid}/artifacts?per_page=100","artifacts")
    result=[]
    for name in artifact_names:
        matches=[a for a in data if a["name"]==name]
        require(len(matches)==1 and not matches[0]["expired"],"admission_artifact_unavailable")
        a=matches[0];o=a["workflow_run"]
        require(o["id"]==rid and o["head_sha"]==current["head_sha"] and o["head_branch"]=="main" and o["repository_id"]==REPO_ID,"admission_artifact_origin")
        result.append((current,j,a))
    return result
def proof(selected,get=gh):
    _,_,a=selected
    raw=get("actions/artifacts/"+str(a["id"])+"/zip",binary=True)
    require(a["digest"]=="sha256:"+hashlib.sha256(raw).hexdigest() and len(raw)==a["size_in_bytes"],"admission_proof_zip")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.namelist()==["result.json"] and z.testzip() is None and not stat.S_ISLNK(z.infolist()[0].external_attr>>16),"admission_proof_entries")
        return json.loads(z.read("result.json"))
def admit(out,mode,state,result,*,status_history=None,runner=clean_runner,chunk_size=ev.CHUNK_SIZE,build_overlay=True):
    require(not out.exists(),"admission_new_output")
    out.mkdir(parents=True)
    require(result["publication"] is False,"admission_publication")
    actual=sh.validate(state) if mode=="status" else hist.validate(state,chunk_size=chunk_size)
    require(result["state"]==actual,"admission_state_mismatch")
    rows={}
    def emit(sid,bundle):
        verified=verified_state(bundle,S[sid]);d=artifact_digest(verified)[0]
        dest=out/"collections"/sid.replace(":","_")
        dest.parent.mkdir(parents=True,exist_ok=True);shutil.copytree(bundle,dest)
        require(artifact_digest(verified_state(dest,S[sid]))[0]==d,"admission_copy_integrity")
        rows[sid]={"status":"ok","artifactSetSha256":d}
    if mode=="status":
        if result["status"]=="complete":
            require(actual["pending"] is None and actual["lastGood"] is not None,"admission_status_complete")
            emit(STATUS,state/"last-good")
        else:require(result["status"] in ("checkpoint","deferred") and (result["status"]!="checkpoint" or actual["pending"] is not None),"admission_status_state")
    else:
        phase=result["phase"];require(phase in ("full","daily"),"admission_phase")
        if result["status"]=="complete":
            sid=FULL if phase=="full" else DAILY
            require(actual["pending"] is None and actual["baselineSource"]==sid,"admission_tariff_complete")
            emit(sid,state/"baseline")
            if build_overlay:
                bundle,selection=sh.optional_status(state/"baseline",status_history)
                try:
                    r=overlay_step(out/"overlay",state/"baseline",status_bundle=bundle,runner=runner)
                    require(r["parentSetSha256"]==actual["baselineSetSha256"],"admission_overlay_parent")
                    emit(OVERLAY,out/"overlay/collection")
                    rows[OVERLAY]["optionalStatus"]=selection
                except Exception as e:rows[OVERLAY]={"status":"blocked","exceptionType":type(e).__name__}
        elif result["status"]=="deferred":
            require(result.get("reason")=="provider_prejoin_retry_after" and isinstance(result.get("resumeNotBeforeUtc"),str),
                    "admission_tariff_deferral")
        else:require(result["status"]=="checkpoint" and actual["pending"] is not None and actual["pending"]["mode"]==phase,"admission_tariff_checkpoint")
    write(out/"admission.json",{"phase":mode,"producerStatus":result["status"],"rows":rows,"publication":False})
    return rows
def main():
    p=argparse.ArgumentParser();p.add_argument("--cron",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule","admission_main_only")
    require(not a.out.exists() and a.out.resolve()!=ROOT and ROOT not in a.out.resolve().parents,"admission_new_workdir")
    require(not os.environ.get("ELECTROVERSE_API_KEY"),"admission_no_supplier_credential")
    current=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    require(current["head_sha"]==os.environ["GITHUB_SHA"],"admission_head")
    mode=request(a.cron);is_status=mode=="status"
    job=STATUS_JOB if is_status else hist.JOB
    artifact=STATUS_ARTIFACT if is_status else hist.ARTIFACT
    selected,proof_selected=locate(current,job,[artifact,job+"-proof"])
    a.out.mkdir(parents=True)
    state=a.out/"producer";hist.restore(selected,state,gh,validator=sh.validate if is_status else None)
    r=proof(proof_selected)
    status_history,issue=(None,None) if is_status else optional_previous(current,a.out/"prior-status")
    rows=admit(a.out/"result",mode,state,r,status_history=status_history)
    write(a.out/"provenance.json",{"producerRunId":current["id"],"producerJobId":selected[1]["id"],"producerArtifactId":selected[2]["id"],"proofArtifactId":proof_selected[2]["id"],"producerHeadSha":current["head_sha"],"optionalStatusHistoryIssue":issue,"rows":rows,"publication":False})
if __name__=="__main__":main()
