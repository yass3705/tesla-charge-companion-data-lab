#!/usr/bin/env python3
"""Read only GitHub-native IONITY failure evidence before any new provider call."""
import hashlib,io,json,os,stat,subprocess,sys,zipfile
from datetime import datetime,timezone
REPO="yass3705/tesla-charge-companion-data-lab"
REPO_ID=1339783323
ART="tcc-v9-ionity-partial-evidence"
JOB="collect (FR:ionity_direct_family, FR_ionity_direct_family)"
STEP="Retain IONITY partial evidence"
def require(t,code):
    if not t:raise ValueError(code)
def gh(path,*,binary=False):
    data=subprocess.run(["gh","api","repos/"+REPO+"/"+path],check=True,capture_output=True,timeout=90).stdout
    return data if binary else json.loads(data)
def at(s):return datetime.fromisoformat(s.replace("Z","+00:00"))
def pages(get,path,key):
    rows=[]
    for p in range(1,21):
        data=get(path+("&" if "?" in path else "?")+f"per_page=100&page={p}")
        rows.extend(data[key])
        if len(data[key])<100:
            require(len(rows)==data["total_count"],"ionity_history_incomplete")
            return rows
    raise ValueError("ionity_history_limit")
def origin(run):
    return run.get("repository",{}).get("id")==REPO_ID and run.get("head_branch")=="main" and run.get("path")==".github/workflows/v9-scheduled.yml" and run.get("run_attempt")==1 and run.get("event") in ("schedule","workflow_dispatch")
def decision(receipt,now):
    require(receipt.get("schemaVersion")==1 and receipt.get("source")=="FR:ionity_direct_family" and receipt.get("status")=="partial_review_only" and receipt.get("publication") is False,"ionity_receipt")
    rows=receipt.get("countries",[])
    require([p.get("country") for p in rows]==["FR","IT","DE","GB"],"ionity_country_order")
    for row in rows:
        if row.get("status")!="failed":continue
        reason=row.get("reason")
        if reason=="provider_refused":return "provider_refused_review_required"
        wait=row.get("retryAfterUntil")
        if wait=="unbounded_review_required":return "retry_after_unbounded"
        if wait is not None and at(wait)>now:return "retry_after_pending"
        if reason=="provider_rate_limited" and wait is None:return "rate_limit_no_window_review_required"
    return "allowed"
def check(current,get=gh,now=None):
    now=now or datetime.now(timezone.utc)
    require(origin(current),"ionity_current_origin")
    items=pages(get,"actions/artifacts?name="+ART,"artifacts")
    hits=[a for a in items if a.get("name")==ART and a.get("workflow_run",{}).get("head_branch")=="main" and a.get("workflow_run",{}).get("id")!=current["id"] and at(a["created_at"])<=now]
    hits.sort(key=lambda a:(at(a["created_at"]),a["id"]),reverse=True)
    for artifact in hits:
        o=artifact["workflow_run"];run=get("actions/runs/"+str(o["id"]))
        if not origin(run):continue
        require(run["workflow_id"]==current["workflow_id"] and run["status"]=="completed" and run["head_sha"]==o["head_sha"] and o["repository_id"]==REPO_ID and not artifact["expired"],"ionity_prior_origin")
        jobs=pages(get,f"actions/runs/{run['id']}/attempts/1/jobs","jobs")
        found=[j for j in jobs if j["name"]==JOB]
        require(len(found)==1,"ionity_prior_job")
        j=found[0]
        require(j["run_id"]==run["id"] and j["head_sha"]==run["head_sha"] and j["status"]=="completed" and j["conclusion"]=="failure" and any(s["name"]==STEP and s["conclusion"]=="success" for s in j["steps"]),"ionity_prior_upload")
        require(0<artifact["size_in_bytes"]<=100_000_000,"ionity_archive_size")
        raw=get("actions/artifacts/"+str(artifact["id"])+"/zip",binary=True)
        require(len(raw)==artifact["size_in_bytes"] and artifact["digest"]=="sha256:"+hashlib.sha256(raw).hexdigest(),"ionity_archive_digest")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names=z.namelist()
            require(len(names)==len(set(names)) and "receipt.json" in names and not any(stat.S_ISLNK(i.external_attr>>16) or i.is_dir() for i in z.infolist()) and sum(i.file_size for i in z.infolist())<=150_000_000 and z.testzip() is None,"ionity_archive_contract")
            receipt=json.loads(z.read("receipt.json"))
            expect={"receipt.json"}
            for row in receipt["countries"]:
                if row["status"]=="verified_independent_country":
                    p=row["path"]
                    require(p.startswith("verified/") and p.count("/")==1 and p.endswith(".json.gz"),"ionity_verified_path")
                    require(hashlib.sha256(z.read(p)).hexdigest()==row["sha256"],"ionity_verified_digest")
                    expect.add(p)
            require(set(names)==expect,"ionity_archive_entries")
        require(at(receipt["checkedAt"])<=at(artifact["created_at"])<=now,"ionity_receipt_time")
        return decision(receipt,now)
    return "allowed"
def main():
    try:
        current=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
        require(current["head_sha"]==os.environ["GITHUB_SHA"] and os.environ["GITHUB_REF"]=="refs/heads/main","ionity_current_binding")
        status=check(current)
    except Exception:
        print("IONITY preflight held: native failure evidence unavailable or unverifiable",file=sys.stderr);return 1
    print("IONITY preflight: "+status)
    return 0 if status=="allowed" else 1
if __name__=="__main__":raise SystemExit(main())
