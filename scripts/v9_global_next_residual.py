#!/usr/bin/env python3
"""Remaining renewal audit on exact 97-route baseline; no provider acquisition."""
import collections,gzip,json,os,re,subprocess,sys,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,sha,gh,safe_path
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_residual_renewals import S
from scripts.v9_verified_renewal_inputs import verified_state,seal
from v9_rebuild.orchestrator import artifact_digest
from v9_rebuild import electra_residual_audit as ea,electra_france,waat_monta_public as wp,waat_monta_sharded as ws
def signed(sid,stage):
    stage.mkdir(parents=True)
    r=json.loads((ROOT/S[sid]["evidence"]).read_bytes())
    j=gh("actions/jobs/"+str(r["jobId"]))
    need(j["run_id"]==r["runId"] and j["head_sha"]==r["runHeadSha"] and j["conclusion"]=="success","signed_source_job")
    fs=r.get("files",r.get("sourceFiles"))
    with archive(r["runId"],r["runHeadSha"],r["artifactId"],r["artifactZipSha256"],r.get("artifactZipBytes")) as z:
        prefix="objects/"+sid.replace(":","_")+"/"+r["artifactSetSha256"]+"/"
        for f in fs:
            exact=prefix+f["path"]
            names=[exact] if exact in z.namelist() else [n for n in z.namelist() if n==f["path"] or n.endswith("/"+f["path"])]
            need(len(names)==1,"signed_path")
            b=z.read(names[0]);need(len(b)==f["bytes"] and sha(b)==f["sha256"],"signed_hash")
            p=stage/safe_path(f["path"]);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    need(artifact_digest(stage)==(r["artifactSetSha256"],sorted(fs,key=lambda f:f["path"])),"signed_set")
    return r
def parent(sid,root):
    root.mkdir();stage=root/"staged"
    r=signed(sid,stage);seal(root,S[sid],stage,parent_sha=None)
    return r
def electra_bound(out,ep,np,runner):
    """Only explicit immutable parent objects; no checked-in input fallback."""
    e=verified_state(ep,S["FR:electra_platform"]);n=verified_state(np,S["FR:irve_national"])
    ed,nd=artifact_digest(e),artifact_digest(n)
    out.mkdir();stage=out/"staged"
    ea.run(stage,electra_state=e,national_state=n,runner=runner)
    ea.validate_output(stage)
    p=json.loads((stage/ea.PROVENANCE).read_bytes())
    expected={str(f):sha((n/f if f==ea.NATIONAL else e/f).read_bytes()) for f in ea.INPUTS}
    need(p["inputSha256"]==expected,"electra_explicit_parent_hash")
    need(artifact_digest(e)==ed and artifact_digest(n)==nd,"electra_parent_mutation")
    p.update(parentSets={"FR:electra_platform":ed[0],"FR:irve_national":nd[0]},crossGenerationAudit=True,publication=False)
    write(stage/ea.PROVENANCE,p);report=ea.validate_output(stage)
    row=seal(out,S["FR:electra_residual_audit"],stage,parent_sha=ed[0])
    return {"status":"explicit_parent_rebuild_pass","parentSets":p["parentSets"],"inputSha256":expected,"artifactSetSha256":row["artifact_set_sha256"],"cases":report["counts"]["total"],"automaticPublication":report["triage"]["eligibleForAutomaticPublication"],"freshAcquisition":False}
def electra(root,env):
    root.mkdir()
    er=parent("FR:electra_platform",root/"electra");nr=parent("FR:irve_national",root/"irve")
    def runner(command,**kw):return subprocess.run(command,env=env,**kw)
    proof=electra_bound(root/"audit",root/"electra",root/"irve",runner)
    need(proof["automaticPublication"]==0,"residual_price_not_admitted")
    n=verified_state(root/"irve",S["FR:irve_national"])/ea.NATIONAL
    original=n.read_bytes()
    try:
        n.write_bytes(original+b" ")
        try:electra_bound(root/"tampered",root/"electra",root/"irve",runner)
        except (ValueError,OSError):pass
        else:raise ValueError("tampered_national_accepted")
    finally:n.write_bytes(original)
    need(not (root/"tampered/manifest.json").exists(),"tampered_parent_admitted")
    proof.update(signedArtifacts={"electra":er["artifactId"],"irve":nr["artifactId"]},tamperedParentRejected=True,recurringSelectionPending=True)
    return proof
def waat(root):
    root.mkdir();a=root/"sharded";b=root/"public"
    ar=signed("FR:waat_monta_sharded",a);br=signed("FR:waat_monta_public",b)
    s=ws.validate_output(a);p=wp.validate_output(b)
    need(sha((a/ws.INPUT).read_bytes())==sha((b/wp.INPUT).read_bytes()),"waat_inventory_generation_mismatch")
    si={x["stationIdNormalized"]:x for x in s["stations"]};pi={x["stationIdNormalized"]:x for x in p["stations"]}
    need(set(si)==set(pi),"waat_station_scope_mismatch")
    sm={k:{"charge_point_group:"+str(g["montaGroupId"]) for g in x.get("montaGroups",[])} for k,x in si.items()}
    pm={k:{g["key"] for g in x.get("montaMatches",[])} for k,x in pi.items()}
    sg=set.union(set(),*sm.values());pg={x["key"] for x in p["directGroups"]}
    details={x["key"]:x for x in p["directGroups"]}
    missing=pg-sg;extra=sg-pg;common=sg&pg
    changed=[k for k in si if sm[k]!=pm[k]]
    # These are detailed fields, not price guesses. Preserve only counts in public ledger.
    fee_groups=sum(any(re.search(r"idle|parking|fee|fixed_min|minute",json.dumps(v,ensure_ascii=False),re.I) for v in x.get("pricingFields",{}).values()) for x in details.values())
    plan={"schemaVersion":1,"inventorySha256":sha((a/ws.INPUT).read_bytes()),"shardedArtifactId":ar["artifactId"],"publicArtifactId":br["artifactId"],"stations":len(si),"shardedGroups":len(sg),"publicGroups":len(pg),"commonGroups":len(common),"publicOnlyGroups":sorted(missing),"shardedOnlyGroups":sorted(extra),"differentStationMatchSets":len(changed),"detailedFeeGroups":fee_groups,"detailTargetsFromShards":sorted(sg),"mapRequestsRequiredForKnownShardGroups":0,"fullPublicParity":not missing and not extra and not changed,"publication":False}
    write(root/"scope-proof.json",plan)
    return {"status":"map_reuse_scope_gap" if not plan["fullPublicParity"] else "map_scope_parity_pass_detail_implementation_pending","stations":len(si),"shardedGroups":len(sg),"publicGroups":len(pg),"commonGroups":len(common),"publicOnly":len(missing),"shardedOnly":len(extra),"differentStationMatchSets":len(changed),"detailedFeeGroups":fee_groups,"sameInventory":True,"freshAcquisition":False,"scopeProof":plan}
def tariff_only(out,base,admission_candidate):
    full=admission_candidate(out)
    path=out/"v9-scheduled-electroverse.yml.reviewed";c=path.read_text()
    old=yaml.load(base,Loader=yaml.BaseLoader)
    c=c.replace(" || github.event.schedule == '47 12 * * *'","").replace("    - cron: '47 12 * * *'\n","")
    start=c.index("\n  electroverse-status-cycle:");end=c.index("\n  electroverse-admission:",start)
    c=c[:start]+c[end:]
    c=c.replace("needs: [electroverse-cycle, electroverse-status-cycle]","needs: [electroverse-cycle]").replace("(needs.electroverse-cycle.result == 'success' || needs.electroverse-status-cycle.result == 'success')","needs.electroverse-cycle.result == 'success'")
    start=c.index("      - name: Retain validated FR:electroverse_status\n");end=c.index("      - name: Retain validated FR:electroverse_overlay\n",start)
    c=c[:start]+c[end:]
    c=c.replace('"FR:electroverse_daily","FR:electroverse_status","FR:electroverse_overlay"','"FR:electroverse_daily","FR:electroverse_overlay"')
    after=yaml.load(c,Loader=yaml.BaseLoader)
    need(all(after["jobs"][k]==v for k,v in old["jobs"].items()),"electroverse_existing_jobs")
    need(set(after["jobs"])-set(old["jobs"])=={"electroverse-cycle","electroverse-admission"},"tariff_only_jobs")
    need([v["cron"] for v in after["on"]["schedule"]]==[v["cron"] for v in old["on"]["schedule"]]+["47 22 * * *","17 0 * * 0"],"tariff_only_slots")
    need("47 12 * * *" not in c and "electroverse-status-cycle" not in c,"no_status_activation")
    need("ELECTROVERSE_API_KEY" not in json.dumps(after["jobs"]["electroverse-admission"]),"admission_no_supplier_key")
    p=out/"v9-scheduled-electroverse-tariffs-only.yml.reviewed";p.write_text(c)
    return {"status":"tariff_only_candidate_review_required","candidateSha256":sha(p.read_bytes()),"sources":["FR:electroverse_full","FR:electroverse_daily","FR:electroverse_overlay"],"statusRouteExcluded":True,"newCronExpressions":2,"productionImporterPending":True,"installed":False,"fullCandidate":full}
def audit(out,plan,git,admission_candidate):
    a=plan["nextResidualAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==95 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==40,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("residual-schedule-candidate.json"))
        need(prev["status"]=="PASS" and set(prev["sources"])==set(a["installedNow"]),"installed_delta")
        prior_yaml=z.read("v9-scheduled-residual-reviewed.yml")
        need(sha(prior_yaml)==prev["candidateSha256"],"prior_candidate_hash")
    base=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml")
    need(base.encode()==prior_yaml,"installed_exact")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    for sid in a["installedNow"]:write(out/"installed"/(sid.replace(":","_")+".json"),rows.pop(sid))
    need(len(rows)==38 and sum(r["status"]=="preserved_disposition" for r in rows.values())==8,"remaining_scope")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        (guard/"deny.cjs").write_text("const net=require('node:net'); const dns=require('node:dns');const deny=()=>{throw new Error('offline_network_forbidden')};net.Socket.prototype.connect=deny;net.connect=deny;net.createConnection=deny;dns.lookup=deny;dns.resolve=deny;")
        env={k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
        env["PYTHONPATH"]=str(guard)+os.pathsep+str(ROOT)+os.pathsep+str(ROOT/"scripts")
        env["NODE_OPTIONS"]="--require="+str(guard/"deny.cjs")
        probe=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
        need(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
        proofs={}
        for sid,fn in [("FR:electra_residual_audit",lambda:electra(root/"electra-audit",env)),("FR:waat_monta_public",lambda:waat(root/"waat"))]:
            try:proofs[sid]=fn()
            except Exception as e:proofs[sid]={"status":"blocked",**err(e)}
            rows[sid].update(nextResidualQualification=proofs[sid],newExecution=True)
        try:q=tariff_only(out,base,admission_candidate)
        except Exception as e:q={"status":"candidate_blocked",**err(e)}
        write(out/"electroverse-tariff-only-candidate.json",q)
    for sid in ("FR:electroverse_full","FR:electroverse_daily","FR:electroverse_overlay","FR:electroverse_status"):
        rows[sid]["tariffOnlyCandidate"]=q
    # Keep explicit disposition and actual unresolved dependency for every contract.
    groups=collections.Counter()
    for sid,row in sorted(rows.items()):
        group=row.get("implementationGroup","preserved_disposition")
        groups[group]+=1
        write(out/"individual"/(sid.replace(":","_")+".json"),row)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":97,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":38,"activeRemaining":30,"installed":97,"newExecutions":2,"outcomes":{s:p["status"] for s,p in proofs.items()},"groups":dict(groups),"tariffOnlyCandidate":q,"supplierCalls":0,"publication":False})
