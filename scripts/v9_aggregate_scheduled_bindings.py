#!/usr/bin/env python3
"""Bind verified scheduled objects, never manufacture missing aggregate inputs."""
import collections,json,tempfile,shutil,re
from pathlib import Path
from scripts.v9_global_closure import write,sha,gh,REPO_ID,safe_path
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_residual_renewals import S
from scripts.v9_verified_renewal_inputs import verified_state
from scripts.v9_fixed_core_scheduled import WORKFLOW,restore
from v9_rebuild.orchestrator import artifact_digest

def parent(root,p,base):
    sid=p["source"];spec=S[sid]
    r=gh("actions/runs/"+str(p["runId"]))
    need(r["head_sha"]==base and r["head_branch"]=="main" and r["event"]=="schedule" and r["status"]=="completed" and r["repository"]["id"]==REPO_ID and r["workflow_id"]==WORKFLOW and r["run_attempt"]==1,"scheduled_run_identity")
    j=gh("actions/jobs/"+str(p["jobId"]))
    need(j["run_id"]==r["id"] and j["head_sha"]==base and j["status"]=="completed" and j["conclusion"]=="success" and j["name"]==p["jobName"] and (j["name"].startswith("direct-evidence ("+sid+",") or j["name"]=="reviewed-renewal ("+sid+")"),"scheduled_job_identity")
    a=gh("actions/artifacts/"+str(p["artifactId"]));origin=a["workflow_run"]
    need(a["name"]=="tcc-v9-collection-"+sid.replace(":","_") and a["digest"]=="sha256:"+p["sha256"] and a["size_in_bytes"]==p["bytes"] and not a["expired"] and origin["head_branch"]=="main" and origin["head_sha"]==base and origin["id"]==r["id"] and origin["repository_id"]==REPO_ID,"scheduled_artifact_origin")
    info=restore((r,j,a),root,spec)
    state=verified_state(root,spec)
    digest,files=artifact_digest(state)
    need(info["artifactSetSha256"]==digest,"scheduled_set")
    return {"status":"verified_scheduled_object","source":sid,"runId":r["id"],"jobId":j["id"],"artifactId":a["id"],"artifactZipSha256":p["sha256"],"artifactSetSha256":digest,"registryManifestSha256":spec["manifest_sha256"],"files":files,"producerCompletedAt":j.get("completed_at"),"collectionManifestSha256":sha((root/"manifest.json").read_bytes())},state

def bindings(ledger,objects,root):
    # The ledger is an exact path and configured-owner contract, not filename similarity.
    # No preference among competing sources. A current object can be a new version of a path.
    result={};staged=[]
    for path,v in sorted(ledger.items()):
        safe_path(path)
        owners=v.get("configured",[])
        hit=[]
        for sid in owners:
            if sid not in objects:continue
            q,state=objects[sid]
            fs=[f for f in q["files"] if f["path"]==path]
            if fs:hit.append((sid,q,state,fs[0]))
        if len(owners)>1:status="ambiguous_owner"
        elif not owners:status="no_configured_owner"
        elif not hit:status="configured_object_not_verified_in_selected_runs"
        else:
            need(len(hit)==1,"one_owner")
            sid,q,state,f=hit[0];b=(state/path).read_bytes()
            need(len(b)==f["bytes"] and sha(b)==f["sha256"],"bound_file")
            staged.append((path,b))
            result[path]={"status":"verified_scheduled_binding","source":sid,"runId":q["runId"],"jobId":q["jobId"],"artifactId":q["artifactId"],"artifactSetSha256":q["artifactSetSha256"],"sha256":f["sha256"],"bytes":f["bytes"],"configuredOwners":owners,"historicalSha256":v.get("sha256")}
            continue
        result[path]={"status":status,"configuredOwners":owners,"historicalSha256":v.get("sha256")}
    root.mkdir(parents=True)
    for path,b in staged:
        f=root/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
    need(set(path for path,_ in staged)=={p for p,v in result.items() if v["status"]=="verified_scheduled_binding"},"staged_scope")
    need(all(sha((root/path).read_bytes())==result[path]["sha256"] for path,_ in staged),"staged_hash")
    return {"status":"partial_explicit_scheduled_inputs","requiredPaths":len(ledger),"verifiedPaths":len(staged),"counts":dict(collections.Counter(v["status"] for v in result.values())),"paths":result,"completeGeneration":len(staged)==len(ledger),"historicalFallbackUsed":False,"automaticPublication":False}

def audit(out,plan,git):
    a=plan["scheduledBindingAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); prior=old["rows"]
        need(old["installed"]==107 and old["publication"] is False,"prior_scope")
        need(len(prior)==len({r["source"] for r in prior})==28 and all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"prior_rows")
    q=a["qovoltisProof"]
    with archive(a["runId"],a["headSha"],q["artifactId"],q["sha256"],q["bytes"]) as z:
        proof=json.loads(z.read("proof.json"))
        need(proof["status"]=="official_source_unavailable" and proof["pages"]["nomadTerms"]["httpStatus"]==proof["pages"]["adHoc"]["httpStatus"]==522 and proof["pages"]["dataGouvOrg"]["status"]==200,"qovoltis_http_scope")
    write(out/"qovoltis-scheduled-failure.json",{"status":"supplier_origin_unavailable","proof":proof,"preserveLastGood":True,"methodChange":False,"retryLaunched":False})
    rows={r["source"]:dict(r,newExecution=False) for r in prior}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(active)==20 and active==set(a["sources"]),"scope")
    objects={};reports={}
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        for p in a["scheduledParents"]:
            sid=p["source"];need(sid not in reports,"duplicate_selected_source")
            try:
                q,state=parent(root/sid.replace(":","_"),p,plan["base"])
                objects[sid]=(q,state)
            except Exception as e:q={"status":"blocked","source":sid,**err(e)}
            reports[sid]=q
        for sid in ("FR:canonical","FR:treated_reliability","CH:swiss_bundle"):
            r=rows[sid]
            ledger=r["exactWaatReview"]["paths"] if sid=="FR:canonical" else r["postWaatReview"]["paths"]
            q=bindings(ledger,objects,root/"bound"/sid.replace(":","_"))
            # Retain exact references and hashes, not duplicate raw supplier payloads.
            write(out/"aggregate-inputs"/(sid.replace(":","_")+".json"),q)
            r.update(newExecution=True,scheduledBindingReview=q)
    write(out/"scheduled-parent-results.json",{"objects":reports,"unpairedArtifacts":a["unpairedArtifacts"],"verifiedSources":len(objects),"selectedSources":len(reports),"publication":False})
    for sid,r in sorted(rows.items()):
        r.setdefault("scheduledBindingReview",{"status":"prior_gate_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"activeRemaining":20,"installed":107,"newExecutions":3,"verifiedScheduledSources":len(objects),"selectedScheduledSources":len(reports),"aggregateVerifiedPaths":{sid:rows[sid]["scheduledBindingReview"]["verifiedPaths"] for sid in ("FR:canonical","FR:treated_reliability","CH:swiss_bundle")},"publication":False})
