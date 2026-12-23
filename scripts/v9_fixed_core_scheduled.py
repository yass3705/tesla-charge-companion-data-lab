#!/usr/bin/env python3
"""Scheduled fixed-core continuation from exact last-good source, never silent rewind."""
import argparse,hashlib,io,json,os,re,stat,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,REPO
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_verified_renewal_inputs import require,verified_state,seal,fixed_continuation
from v9_rebuild.orchestrator import read_sources,artifact_digest,safe_relative
from v9_rebuild import france_fixed_core,spain_fixed_core,france_fixed_watch
WORKFLOW=425938005
TITLE="V9 fixed core renewal"
CUTOFF="2026-11-30T09:00:00Z"
MOD={"FR:fixed_tariff_core":france_fixed_core,"ES:fixed_tariff_core":spain_fixed_core,"FR:fixed_tariff_watch":france_fixed_watch}
def digest(raw):return hashlib.sha256(raw).hexdigest()
def identity(run, *, first_attempt=True):
    attempt=run["run_attempt"]
    return run["workflow_id"]==WORKFLOW and run["head_branch"]=="main" and run["event"]=="schedule" and run["display_title"]==TITLE and run["repository"]["id"]==REPO_ID and type(attempt) is int and (attempt==1 if first_attempt else 1<=attempt<=10)
def job_name(sid):return {"FR:fixed_tariff_watch":"fixed-watch-renewal","FR:belib":"belib-last-good-renewal"}.get(sid,"fixed-core-renewal ("+sid+")")
def artifact_name(sid):return "tcc-v9-collection-"+sid.replace(":","_")
def latest_source_job(run,sid,get,all_items):
    """Use attempt-specific history, including jobs not rerun with a failed sibling.
    Never accept a successful job from an unrelated run or attempt.
    """
    attempts=run["run_attempt"]
    for attempt in range(attempts,0,-1):
        path=(f"actions/runs/{run['id']}/jobs?per_page=100" if attempts==1
              else f"actions/runs/{run['id']}/attempts/{attempt}/jobs?per_page=100")
        jobs=all_items(get,path,"jobs")
        matches=[j for j in jobs if j["name"]==job_name(sid)]
        if not matches and (attempt>1 or sid in {"FR:fixed_tariff_watch","FR:belib"}):
            continue
        require(len(matches)==1,"source_job_identity")
        j=matches[0]
        require(j["run_id"]==run["id"] and j["head_sha"]==run["head_sha"] and j["status"]=="completed","source_job_provenance")
        if attempts>1:
            require(j.get("run_attempt")==attempt,"source_job_attempt")
        if j["conclusion"]=="success":
            return j
        require(j["conclusion"] in ("failure","cancelled","timed_out","skipped"),"source_job_conclusion")
    return None

def verify_rerun_artifact(run,j,a,sid,get):
    """Bind the one unique surviving archive to its exact successful upload job.
    Do not print or persist job logs. A missing log or mismatched upload fails closed.
    """
    step=[s for s in j.get("steps",[]) if s["name"]=="Retain verified generation"]
    require(len(step)==1 and step[0]["status"]=="completed" and step[0]["conclusion"]=="success","retry_upload_step")
    # Reviewed one-time continuity anchor. The owner-visible job log API
    # independently bound each archive to its exact attempt; the scheduled
    # GITHUB_TOKEN cannot retrieve these historical logs. Nothing else is
    # admitted by this exception, and restore() re-verifies the archive.
    reviewed={
        "FR:fixed_tariff_core":(146999019682,15687669464,"81dbaf5f5e02774abbd8ca30c5fad0761660aa0a0b6b43499923b22fef206649",10168),
        "FR:fixed_tariff_watch":(146999004991,15687844408,"ef6546981c933a25d4c93d30f048e429d565ef7bf13332b3a21c3ff241aac7d3",7802),
        "FR:belib":(146999001417,15687438738,"91f787ea06121aa6c4f4b8afd6750e9888d2d861f3bde5b04d0db3c0a8739678",38478),
    }
    if run["id"]==47041317903 and sid in reviewed:
        jid,aid,sha,size=reviewed[sid]
        require(run["head_sha"]=="a34c4da87534d39bd112fc8ea1d4a11161cf27d8"
                and run["run_attempt"]==2 and j.get("run_attempt")==2
                and (j["id"],a["id"],a["digest"],a["size_in_bytes"])==(jid,aid,"sha256:"+sha,size),
                "reviewed_rerun_anchor_mismatch")
        return
    raw=get(f"actions/jobs/{j['id']}/logs",binary=True)
    require(isinstance(raw,bytes) and len(raw)<=8*1024*1024,"retry_job_log_bound")
    log=raw.decode("utf-8")
    name=re.escape(artifact_name(sid))
    ident=str(a["id"])
    require(isinstance(a.get("digest"),str) and a["digest"].startswith("sha256:"),"retry_artifact_digest")
    digest=a["digest"].removeprefix("sha256:")
    require(re.fullmatch(r"[a-f0-9]{64}",digest) is not None,"retry_artifact_digest")
    # The official upload-action log must bind SHA, named archive and ID in
    # one upload, not unrelated occurrences in another step or proof upload.
    proof=re.compile(r"SHA256 digest of uploaded artifact zip is "+digest+
        r"\r?\n[^\r\n]*Finalizing artifact upload\r?\n[^\r\n]*Artifact "+name+
        r"\.zip successfully finalized\. Artifact ID "+ident+r"(?:\r?\n|$)")
    size=re.compile(r"Artifact "+name+r" has been successfully uploaded! Final size is "+
        str(a["size_in_bytes"])+r" bytes\. Artifact ID is "+ident+r"(?:\r?\n|$)")
    matches=list(proof.finditer(log));sizes=list(size.finditer(log))
    require(len(matches)==1 and len(sizes)==1 and matches[0].end()<=sizes[0].start() and "\n" not in log[matches[0].end():sizes[0].start()],"retry_artifact_upload_proof")

def _latest_schedule(current,sid,get=gh):
    # Runs ordered newest-first by the API; stop before the rollout boundary.
    require(identity(current),"current_run_identity")
    seen=set()
    for page in range(1,21):
        data=get(f"actions/workflows/{WORKFLOW}/runs?branch=main&event=schedule&per_page=100&page={page}")
        runs=data["workflow_runs"]
        for run in runs:
            if run["id"] in seen:raise ValueError("history_duplicate_run")
            seen.add(run["id"])
            if run["run_number"]>=current["run_number"]:continue
            cutoff={"FR:fixed_tariff_watch":"2026-11-30T16:24:02Z","FR:belib":"2026-11-30T16:40:00Z"}.get(sid,CUTOFF)
            if run["created_at"]<cutoff:return None
            if run["display_title"]!=TITLE:continue
            require(identity(run,first_attempt=False) and run["status"]=="completed","prior_run_identity")
            from scripts.v9_electroverse_cycle_history import all_items
            j=latest_source_job(run,sid,get,all_items)
            if j is None:continue
            data=all_items(get,f"actions/runs/{run['id']}/artifacts?per_page=100","artifacts")
            matches=[a for a in data if a["name"]==artifact_name(sid)]
            # A previously successful source must have its exact artifact.
            # Do not silently use older successful generation or initial seed.
            require(len(matches)==1 and not matches[0]["expired"],"last_good_unavailable")
            a=matches[0];o=a["workflow_run"]
            require(o["id"]==run["id"] and o["head_sha"]==run["head_sha"] and o["head_branch"]=="main" and o["repository_id"]==REPO_ID,"last_good_origin")
            if run["run_attempt"]>1:verify_rerun_artifact(run,j,a,sid,get)
            return run,j,a
        if len(runs)<100:return None
    raise ValueError("history_pagination_limit")

# The one reviewed manual recovery is part of the chronological parent chain,
# not a second acquisition or permission to replay manual runs.
RECOVERY_CORE = {"run":51352128081,"created":"2026-12-23T14:09:06Z",
    "head":"af4169c48709854dbb2656d8593bef71bdabfabb","job":158650221347,
    "artifact":17670633257,"zip":"ff26e540269b11ccf2b7c7c216772645f65f9e2dcd417c86021c4787068d2895","size":10172,
    "proof":17670638154,"proofZip":"c070aff2de737a7c3c4daa82faa659b6fb74806ca850c2d1580b5d248e91bae9","proofSize":486,
    "set":"73a012f113a66e0b35f382ae4f7da6b32ea340d1dad53e80a7be28ae252205b1",
    "manifest":"4919db894e093873af7fbae23ff3206fd78e14a4c1c590473e67ec16613f74a6"}
def recovery_core(get=gh):
    from scripts.v9_electroverse_cycle_history import all_items
    r=RECOVERY_CORE;sid="FR:fixed_tariff_core"
    run=get(f"actions/runs/{r['run']}")
    require((run["id"],run["workflow_id"],run["head_sha"],run["head_branch"],run["event"],run["run_attempt"],
            run["repository"]["id"],run["created_at"],run["status"],run["path"],run["display_title"])==
        (r["run"],465529243,r["head"],"main","workflow_dispatch",1,REPO_ID,r["created"],"completed",
         ".github/workflows/fr-fixed-recovery-20261223.yml","FR fixed tariffs recovery 20261223"),"recovery_parent_run_identity")
    jobs=all_items(get,f"actions/runs/{r['run']}/jobs?per_page=100","jobs")
    matches=[j for j in jobs if j["name"]==job_name(sid)]
    require(len(matches)==1,"recovery_parent_job")
    j=matches[0]
    require((j["id"],j["run_id"],j["head_sha"],j["status"],j["conclusion"])==
        (r["job"],r["run"],r["head"],"completed","success"),"recovery_parent_job")
    for step in ("Retain verified generation","Retain renewal provenance"):
        selected=[s for s in j["steps"] if s["name"]==step]
        require(len(selected)==1 and selected[0]["status"]=="completed" and selected[0]["conclusion"]=="success","recovery_parent_upload")
    arts=all_items(get,f"actions/runs/{r['run']}/artifacts?per_page=100","artifacts")
    def artifact(name,id,sha,size):
        candidates=[a for a in arts if a["name"]==name]
        require(len(candidates)==1,"recovery_parent_artifact_unique")
        a=candidates[0];o=a["workflow_run"]
        require(not a["expired"] and (a["id"],a["digest"],a["size_in_bytes"])==(id,"sha256:"+sha,size)
            and (o["id"],o["head_sha"],o["head_branch"],o["repository_id"])==(r["run"],r["head"],"main",REPO_ID),
            "recovery_parent_artifact_identity")
        return a
    arc=artifact(artifact_name(sid),r["artifact"],r["zip"],r["size"])
    proof=artifact("tcc-v9-fixed-proof-FR_fixed_tariff_core",r["proof"],r["proofZip"],r["proofSize"])
    raw=get(f"actions/artifacts/{proof['id']}/zip",binary=True)
    require(len(raw)==r["proofSize"] and digest(raw)==r["proofZip"],"recovery_parent_proof_integrity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.namelist()==["renewal-proof.json"] and z.testzip() is None
            and not stat.S_ISLNK(z.infolist()[0].external_attr>>16),"recovery_parent_proof_zip")
        p=json.loads(z.read("renewal-proof.json"))
    require(p=={"source":sid,"recoveryRunId":r["run"],"recoveryHead":r["head"],"failedScheduleRunId":51332321825,
         "parent":{"runId":47041317903,"jobId":146999019682,"artifactId":15687669464,
             "artifactSetSha256":"2d5e8848d8b69f26201364c5ae710ec353858f6747ac2032793f08c61929c8a7","mode":"last_good"},
         "result":{"source":sid,"status":"ok","artifactSetSha256":r["set"]},"publication":False},
         "recovery_parent_proof_contract")
    return run,j,arc

def latest(current,sid,get=gh):
    scheduled=_latest_schedule(current,sid,get)
    if (sid=="FR:fixed_tariff_core" and current["created_at"]>RECOVERY_CORE["created"]
            and (scheduled is None or scheduled[0]["created_at"]<RECOVERY_CORE["created"])):
        return recovery_core(get)
    return scheduled

def archive_parent_spec(selected,spec):
    if selected and selected[0]["id"]==RECOVERY_CORE["run"]:
        require(spec["id"]=="FR:fixed_tariff_core" and selected[2]["id"]==RECOVERY_CORE["artifact"],"recovery_parent_registry_identity")
        # This immutable exact archive used the pre-Lidl-fix module hash.
        # Keep the archive manifest unchanged; use its historical registry
        # only to verify that exact parent. All new output seals current spec.
        return dict(spec,manifest_sha256=RECOVERY_CORE["manifest"])
    if selected and spec["id"]=="FR:fixed_tariff_watch" and selected[0]["id"]==47041317903:
        require(selected[1]["id"]==146999004991 and selected[2]["id"]==15687844408
            and selected[2]["digest"]=="sha256:ef6546981c933a25d4c93d30f048e429d565ef7bf13332b3a21c3ff241aac7d3","watch_parent_registry_identity")
        return dict(spec,manifest_sha256="8e8ae26d6645e5b3e5eee5813b96144da15b9b946ae32349f08436e1bbddecaf")
    return spec
def restore(selected,out,spec,get=gh):
    run,job,a=selected
    raw=get("actions/artifacts/"+str(a["id"])+"/zip",binary=True)
    require(a["digest"]=="sha256:"+digest(raw) and a["size_in_bytes"]==len(raw),"last_good_zip_integrity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        require(z.testzip() is None and len(names)==len(set(names)) and not any(stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()),"last_good_zip_structure")
        m=json.loads(z.read("manifest.json"));require(len(m["sources"])==1,"last_good_manifest")
        r=m["sources"][0];sid=spec["id"];d=r["artifact_set_sha256"]
        require(r["source"]==sid and r["status"]=="ok","last_good_source")
        require(isinstance(d,str) and len(d)==64 and all(c in "0123456789abcdef" for c in d),"last_good_set_sha")
        prefix="objects/"+sid.replace(":","_")+"/"+d+"/"
        require(set(names)=={"manifest.json"}|{prefix+f["path"] for f in r["files"]},"last_good_entries")
        require(not out.exists(),"new_parent_required")
        for name in names:
            p=out/safe_relative(name);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(name))
    state=verified_state(out,archive_parent_spec(selected,spec))
    if run["id"]==RECOVERY_CORE["run"]:
        require(sid=="FR:fixed_tariff_core" and artifact_digest(state)[0]==RECOVERY_CORE["set"],"recovery_parent_set")
    if sid=="FR:fixed_tariff_watch" and run["id"]==47041317903:
        require(artifact_digest(state)[0]=="6c79427b69571f8f98aa9488d60eb84d48737c5b2a51820daf979787b75319d0","watch_parent_set")
    return {"runId":run["id"],"jobId":job["id"],"artifactId":a["id"],"artifactSetSha256":artifact_digest(state)[0],"mode":"last_good"}
def bootstrap(out,spec,module):
    out.mkdir();stage=out/"staged";stage.mkdir()
    r=restore_receipt(spec["evidence"],stage)
    require(r["sourceId"]==spec["id"] and r["technicalValidation"]=="PASS" and r["acquisitionKind"]=="source_execution","bootstrap_receipt")
    if spec["id"]=="FR:fixed_tariff_watch":
        module.validate_output(stage,{p:stage/p for p in module.DATA})
    else:module.validate_output(stage)
    require(artifact_digest(stage)[0]==r["artifactSetSha256"],"bootstrap_set")
    seal(out,spec,stage,parent_sha=None)
    return {"runId":r["runId"],"artifactId":r["artifactId"],"artifactSetSha256":r["artifactSetSha256"],"mode":"signed_initial"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",choices=MOD,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule","scheduled_main_only")
    require(not a.out.exists() and a.out.resolve()!=ROOT and ROOT not in a.out.resolve().parents,"new_workdir")
    current=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    require(current["head_sha"]==os.environ["GITHUB_SHA"] and identity(current),"current_run_provenance")
    spec=next(s for s in read_sources() if s["id"]==a.source);module=MOD[a.source]
    a.out.mkdir(parents=True);parent=a.out/"parent";collection=a.out/"collection"
    prior=latest(current,a.source)
    proof=restore(prior,parent,spec) if prior else bootstrap(parent,spec,module)
    # Metadata credential is not passed into the collector subprocess.
    os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
    try:
        r,report=fixed_continuation(collection,spec,module,parent,subprocess.run,parent_spec=archive_parent_spec(prior,spec))
    except (ValueError,RuntimeError,OSError) as exc:
        review=collection/"partial-watch"
        if a.source=="FR:fixed_tariff_watch" and (review/"review.json").is_file():
            (review/"provenance.json").write_text(json.dumps({"source":a.source,"runId":current["id"],"head":current["head_sha"],"parent":proof,"publication":False},indent=2)+"\n")
        raise
    (a.out/"renewal-proof.json").write_text(json.dumps({"source":a.source,"parent":proof,"artifactSetSha256":r["artifact_set_sha256"],"publication":False},indent=2)+"\n")
    print(json.dumps({"source":a.source,"status":"ok","artifactSetSha256":r["artifact_set_sha256"]}))
if __name__=="__main__":main()
