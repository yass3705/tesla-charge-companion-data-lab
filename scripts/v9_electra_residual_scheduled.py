#!/usr/bin/env python3
"""Bind a same-run Electra producer and a recent scheduled IRVE parent; no supplier calls."""
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,write
from scripts.v9_fixed_core_scheduled import restore,WORKFLOW,artifact_name
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_global_next_residual import electra_bound
from scripts.v9_residual_renewals import S
from scripts.v9_verified_renewal_inputs import require
IRVE="FR:irve_national";ELECTRA="FR:electra_platform"
def dt(s):return datetime.fromisoformat(s.replace("Z","+00:00"))
def identity(run):
    return run.get("workflow_id")==WORKFLOW and run.get("head_branch")=="main" and run.get("event")=="schedule" and run.get("repository",{}).get("id")==REPO_ID and run.get("run_attempt")==1
def job_matches(name,sid):
    if sid==ELECTRA:return name=="reviewed-renewal (FR:electra_platform)"
    return name=="restored-national-direct (FR:irve_national, FR_irve_national, 50, , )" or (name.startswith("restored-national-direct (") and "FR:irve_national" in name and "FR_irve_national" in name)
def producer(run,sid,get):
    require(identity(run),"parent_run_identity")
    jobs=all_items(get,f"actions/runs/{run['id']}/jobs?per_page=100","jobs")
    js=[j for j in jobs if job_matches(j["name"],sid)]
    require(len(js)==1,"parent_job_identity")
    j=js[0];require(j["run_id"]==run["id"] and j["head_sha"]==run["head_sha"] and j["status"]=="completed" and j["conclusion"]=="success","parent_job_provenance")
    return j
def origin(run,a,sid):
    o=a["workflow_run"]
    require(a["name"]==artifact_name(sid) and not a["expired"] and o["id"]==run["id"] and o["head_sha"]==run["head_sha"] and o["head_branch"]=="main" and o["repository_id"]==REPO_ID,"parent_artifact_origin")
def same_run(current,get=gh):
    j=producer(current,ELECTRA,get)
    a=all_items(get,f"actions/runs/{current['id']}/artifacts?per_page=100","artifacts")
    hits=[v for v in a if v["name"]==artifact_name(ELECTRA)]
    require(len(hits)==1,"same_run_electra_artifact")
    origin(current,hits[0],ELECTRA)
    return current,j,hits[0]
def recent_irve(current,get=gh):
    require(identity(current),"current_run_identity")
    # Filter by exact artifact name; no scan of unrelated scheduled jobs.
    path="actions/artifacts?name="+artifact_name(IRVE)+"&per_page=100"
    rows=all_items(get,path,"artifacts")
    cutoff=dt(current["created_at"])-timedelta(days=3)
    candidates=[a for a in rows if a.get("workflow_run",{}).get("head_branch")=="main" and cutoff<=dt(a["created_at"])<=dt(current["created_at"])]
    candidates.sort(key=lambda a:(dt(a["created_at"]),a["id"]),reverse=True)
    require(bool(candidates),"recent_scheduled_irve_missing")
    for a in candidates:
        run=get("actions/runs/"+str(a["workflow_run"]["id"]))
        if not identity(run):continue
        require(run["run_number"]<current["run_number"] and run["status"]=="completed","irve_run_order")
        origin(run,a,IRVE);j=producer(run,IRVE,get)
        return run,j,a
    raise ValueError("recent_scheduled_irve_missing")
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule" and os.environ.get("SLOT")=="47 4 * * 1","scheduled_main_only")
    require(not a.out.exists() and ROOT not in a.out.resolve().parents and a.out.resolve()!=ROOT,"new_workdir")
    current=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    require(identity(current) and current["head_sha"]==os.environ["GITHUB_SHA"],"current_run_provenance")
    e=same_run(current);n=recent_irve(current)
    a.out.mkdir(parents=True)
    ep=restore(e,a.out/"electra",S[ELECTRA]);np=restore(n,a.out/"irve",S[IRVE])
    env={k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
    # Offline Node audit cannot perform a provider request.
    guard=a.out/"deny.cjs";guard.write_text("const net=require('node:net'); const dns=require('node:dns');const deny=()=>{throw new Error('offline_network_forbidden')};net.Socket.prototype.connect=deny;net.connect=deny;net.createConnection=deny;dns.lookup=deny;dns.resolve=deny;")
    env["NODE_OPTIONS"]="--require="+str(guard)
    def runner(command,**kw):return subprocess.run(command,env=env,**kw)
    proof=electra_bound(a.out/"collection",a.out/"electra",a.out/"irve",runner)
    require(proof["automaticPublication"]==0,"residual_price_not_admitted")
    write(a.out/"renewal-proof.json",{"electra":ep,"irve":np,"audit":proof,"publication":False})
if __name__=="__main__":main()
