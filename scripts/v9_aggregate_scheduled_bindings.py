#!/usr/bin/env python3
"""Bind verified scheduled objects, never manufacture missing aggregate inputs."""
import collections,json,tempfile,shutil,re,subprocess,sys,os
import yaml
from pathlib import Path
from scripts.v9_global_closure import write,sha,gh,REPO_ID,safe_path
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_residual_renewals import S
from scripts.v9_verified_renewal_inputs import verified_state
from scripts.v9_fixed_core_scheduled import WORKFLOW,restore
from v9_rebuild.orchestrator import artifact_digest
ROOT=Path(__file__).resolve().parents[1]

def producer_refs(workflow):
    doc=yaml.safe_load(workflow)
    job=doc['jobs']['direct-evidence'];checkout=job['steps'][0]['with']['ref']
    default=re.fullmatch(r"\$\{\{ matrix\.ref \|\| '([a-f0-9]{40})' \}\}",checkout)
    need(default is not None,'direct_checkout_contract')
    refs={v['source']:v.get('ref',default.group(1)) for v in job['strategy']['matrix']['include']}
    reviewed=doc['jobs']['reviewed-renewal'];need(reviewed['steps'][0]['with']['ref']=='${{ matrix.ref }}','reviewed_checkout_contract')
    expr=reviewed['strategy']['matrix']['include']
    for block in re.findall(r"'\s*(\[\{.*?\}\])\s*'",expr):
        for v in json.loads(block):
            need(v['source'] not in refs,'duplicate_route')
            refs[v['source']]=v['ref']
    need(all(re.fullmatch(r'[a-f0-9]{40}',v) for v in refs.values()),'producer_ref_format')
    return refs

def load_producer_specs(root,ref,ids):
    # The reviewed workflow chooses a specific source-code checkout; verify the
    # registry using that checkout, not the current consumer adapter digest.
    need(re.fullmatch(r'[a-f0-9]{40}',ref) is not None,'producer_sha')
    subprocess.run(['git','fetch','--no-tags','--depth=1','--filter=blob:none','origin',ref],cwd=ROOT,check=True,capture_output=True,timeout=300)
    work=root/ref
    try:
        subprocess.run(['git','worktree','add','--detach',str(work),ref],cwd=ROOT,check=True,capture_output=True,timeout=420)
        got=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip();need(got==ref,'producer_checkout')
        env={k:v for k,v in os.environ.items() if not re.search(r'TOKEN|SECRET|API_KEY|PASSWORD',k,re.I)}
        env['PYTHONPATH']=str(work)+os.pathsep+str(work/'scripts')
        code="import json,sys; from v9_rebuild.orchestrator import read_sources; wanted=set(sys.argv[1:]); print(json.dumps({s['id']:s for s in read_sources() if s['id'] in wanted}))"
        raw=subprocess.check_output([sys.executable,'-c',code,*sorted(ids)],cwd=work,env=env,text=True,timeout=180)
        out=json.loads(raw);need(set(out)==set(ids),'producer_registry_scope');return out
    finally:
        if work.exists():subprocess.run(['git','worktree','remove','--force',str(work)],cwd=ROOT,capture_output=True,timeout=180,check=True)


def parent(root,p,base,producer_ref,spec):
    sid=p["source"];consumer=S[sid]
    need(spec['id']==sid and spec['module']==consumer['module'] and spec['output_file']==consumer['output_file'] and spec['secret_names']==consumer['secret_names'],'consumer_contract_mismatch')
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
    return {"status":"verified_scheduled_object","source":sid,"runId":r["id"],"jobId":j["id"],"artifactId":a["id"],"artifactZipSha256":p["sha256"],"artifactSetSha256":digest,"producerCheckoutSha":producer_ref,"registryManifestSha256":spec["manifest_sha256"],"consumerRegistryManifestSha256":consumer["manifest_sha256"],"registryVersionChanged":spec["manifest_sha256"]!=consumer["manifest_sha256"],"files":files,"producerCompletedAt":j.get("completed_at"),"collectionManifestSha256":sha((root/"manifest.json").read_bytes())},state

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
            result[path]={"status":"verified_scheduled_binding","source":sid,"runId":q["runId"],"jobId":q["jobId"],"artifactId":q["artifactId"],"artifactSetSha256":q["artifactSetSha256"],"sha256":f["sha256"],"bytes":f["bytes"],"configuredOwners":owners,"historicalSha256":v.get("sha256"),"scheduledWorkflowHeadSha":q["scheduledWorkflowHeadSha"],"fromCurrentMainHead":q["fromCurrentMainHead"],"producerCheckoutSha":q["producerCheckoutSha"],"producerCompletedAt":q["producerCompletedAt"],"latestGenerationProved":False}
            continue
        result[path]={"status":status,"configuredOwners":owners,"historicalSha256":v.get("sha256")}
    root.mkdir(parents=True)
    for path,b in staged:
        f=root/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
    need(set(path for path,_ in staged)=={p for p,v in result.items() if v["status"]=="verified_scheduled_binding"},"staged_scope")
    need(all(sha((root/path).read_bytes())==result[path]["sha256"] for path,_ in staged),"staged_hash")
    current=sum(v["status"]=="verified_scheduled_binding" and v["fromCurrentMainHead"] for v in result.values())
    return {"status":"partial_explicit_scheduled_inputs","requiredPaths":len(ledger),"verifiedPaths":len(staged),"verifiedCurrentMainPaths":current,"verifiedEarlierMainPaths":len(staged)-current,"counts":dict(collections.Counter(v["status"] for v in result.values())),"paths":result,"completeGeneration":len(staged)==len(ledger),"latestGenerationProved":False,"historicalFallbackUsed":False,"automaticPublication":False}

def audit(out,plan,git):
    a=plan["scheduledBindingAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); prior=old["rows"]
        need(old["installed"]==107 and old["publication"] is False,"prior_scope")
        need(len(prior)==len({r["source"] for r in prior})==28 and all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"prior_rows")
    q=a["qovoltisProof"]
    with archive(q["runId"],q["headSha"],q["artifactId"],q["sha256"],q["bytes"]) as z:
        proof=json.loads(z.read("proof.json"))
        need(proof["status"]=="official_source_unavailable" and proof["pages"]["nomadTerms"]["httpStatus"]==proof["pages"]["adHoc"]["httpStatus"]==522 and proof["pages"]["dataGouvOrg"]["status"]==200,"qovoltis_http_scope")
    write(out/"qovoltis-scheduled-failure.json",{"status":"supplier_origin_unavailable","proof":proof,"preserveLastGood":True,"methodChange":False,"retryLaunched":False})
    rows={r["source"]:dict(r,newExecution=False) for r in prior}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(active)==20 and active==set(a["sources"]),"scope")
    objects={};reports={}
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        refs=producer_refs(git("show",plan["base"]+":.github/workflows/v9-scheduled.yml"))
        groups=collections.defaultdict(list)
        route_failures={}; old_refs={plan["base"]:refs}
        for p in a["scheduledParents"]:
            sid=p["source"]; run_head=p.get("runHeadSha",plan["base"])
            try:
                need(sid in refs,"reviewed_producer_ref")
                need(re.fullmatch(r"[a-f0-9]{40}",run_head) is not None,"scheduled_workflow_sha")
                if run_head not in old_refs:
                    subprocess.run(["git","fetch","--no-tags","--depth=1","--filter=blob:none","origin",run_head],cwd=ROOT,check=True,capture_output=True,timeout=300)
                    old_refs[run_head]=producer_refs(git("show",run_head+":.github/workflows/v9-scheduled.yml"))
                if run_head!=plan["base"]:
                    need(p.get("expectedProducerRef")==refs[sid],"pinned_earlier_producer_ref")
                need(old_refs[run_head].get(sid)==refs[sid],"reviewed_producer_route_changed")
                if "expectedProducerRef" in p:need(p["expectedProducerRef"]==refs[sid],"pinned_producer_ref")
                groups[refs[sid]].append(sid)
            except Exception as e:route_failures[sid]={"status":"blocked","source":sid,"scheduledWorkflowHeadSha":run_head,**err(e)}
        producer={};producer_failures=dict(route_failures)
        for ref,ids in groups.items():
            try:producer.update(load_producer_specs(root,ref,ids))
            except Exception as e:
                for sid in ids:producer_failures[sid]={"status":"blocked","source":sid,"producerCheckoutSha":ref,**err(e)}
        for p in a["scheduledParents"]:
            sid=p["source"];need(sid not in reports,"duplicate_selected_source")
            try:
                if sid in producer_failures:
                    reports[sid]=producer_failures[sid];continue
                run_head=p.get("runHeadSha",plan["base"])
                q,state=parent(root/sid.replace(":","_"),p,run_head,refs[sid],producer[sid])
                q.update(scheduledWorkflowHeadSha=run_head,reviewedCurrentMainHeadSha=plan["base"],fromCurrentMainHead=run_head==plan["base"],sameProducerRefAsCurrent=True,latestGenerationProved=False)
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
    current_sources=sum(q["fromCurrentMainHead"] for q,_ in objects.values())
    write(out/"scheduled-parent-results.json",{"objects":reports,"unpairedArtifacts":a["unpairedArtifacts"],"verifiedSources":len(objects),"verifiedCurrentMainSources":current_sources,"verifiedEarlierMainSources":len(objects)-current_sources,"selectedSources":len(reports),"producerCheckoutCount":len(groups),"latestGenerationProved":False,"observedSeparateFailure":a.get("observedSeparateFailure"),"publication":False})
    for sid,r in sorted(rows.items()):
        r.setdefault("scheduledBindingReview",{"status":"prior_gate_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"activeRemaining":20,"installed":107,"newExecutions":3,"verifiedScheduledSources":len(objects),"verifiedCurrentMainSources":current_sources,"verifiedEarlierMainSources":len(objects)-current_sources,"selectedScheduledSources":len(reports),"aggregateVerifiedPaths":{sid:rows[sid]["scheduledBindingReview"]["verifiedPaths"] for sid in ("FR:canonical","FR:treated_reliability","CH:swiss_bundle")},"aggregateEarlierMainPaths":{sid:rows[sid]["scheduledBindingReview"]["verifiedEarlierMainPaths"] for sid in ("FR:canonical","FR:treated_reliability","CH:swiss_bundle")},"latestGenerationProved":False,"publication":False})
