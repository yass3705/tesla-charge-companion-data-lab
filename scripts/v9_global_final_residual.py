#!/usr/bin/env python3
"""One qualification of every open route, with actual scoped checks and explicit remaining gates."""
import collections,concurrent.futures,copy,gzip,importlib,json,os,re,shutil,subprocess,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts"),str(ROOT/"tests")]
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_global_next_residual import signed
from scripts.v9_global_recurring_chains import national
from scripts.v9_global_operational_suite import S,P as SUITES,test
from scripts.v9_verified_renewal_inputs import seal,verified_state,derived
from v9_rebuild.orchestrator import artifact_digest
from v9_rebuild import cwd_script,swiss_move,swiss_bundle,swiss_integration,swiss_ecarup_finalizer
from v9_rebuild import swiss_ebs_closeout,swiss_plenitude_closeout,france_canonical,france_treated_audit
from v9_rebuild import belgium_gap_archive,uk_midhope,atlante_fr_it,bump_tariffs,izivia_fast,uk_open_feeds
from scripts.atlante.extract_atlante import make_unified,validate_unified,country_view
RAW=Path("data/switzerland/ecarup-public-stations.json")
PARENTS={
"CH:ebs_closeout":["CH:ebs_ecarup"],"CH:plenitude_closeout":["CH:plenitude_official"],
"CH:ecarup_coordinate":["CH:ecarup_owner"],"CH:ecarup_finalization":["CH:ecarup_coordinate"],
"CH:swiss_integration":["CH:swiss_bundle"],
"FR:canonical":["FR:irve_national"],"FR:treated_reliability":["FR:canonical","FR:irve_national"],
"FR:izivia_fast":["FR:irve_national"],"FR:waat_monta_public":["FR:waat_inventory","FR:waat_monta_sharded"],
"GB:midhope_verified":["GB:connected_kerb_operator"],"BE:final_gap_archive":["BE:nap"],
"FR:electroverse_status":["FR:electroverse_daily","FR:electroverse_full"],
"FR:bump_tariffs":["FR:bump_inventory_family"]}
GATES={
"CH:ebs_closeout":"renewed_exact_location_evidence_and_current_ebs_parent",
"CH:plenitude_closeout":"current_national_restrictions_and_exact_residual_tariff_evidence",
"BE:final_gap_archive":"archive_only_no_recurring_input_contract",
"CH:ail_emoti":"renewed_official_tariff_and_current_national_context",
"CH:ecarup_finalization":"fresh_ecarup_raw_and_same_generation_coordinate_parent",
"CH:cpi_finalization":"renewed_cpi_tariff_atlas_and_current_reconciliation",
"CH:cci_move":"renewed_move_tariff_evidence_same_national_pin",
"CH:ebs_ecarup":"renewed_ecarup_targeted_national_queries",
"CH:easy_closeouts":"split_agr_soc_atlas_and_bind_current_parent_artifacts",
"CH:ewo_ecarup":"fresh_ecarup_raw_same_national_pin",
"CH:ecarup_owner":"fresh_ecarup_raw_station_acquisition",
"CH:swiss_integration":"complete_verified_swiss_bundle_generation",
"CH:iwb_basel":"renewed_owner_and_tariff_evidence",
"CH:mmn_move":"renewed_move_tariff_evidence_same_national_pin",
"CH:soc_move":"renewed_move_tariff_evidence_same_national_pin",
"FR:atlante_fr_it":"single_file_live_renewal_and_cli_runtime_parity",
"FR:bump_tariffs":"bounded_live_checkpoint_and_schedule_history",
"FR:canonical":"complete_current_source_binding_and_manual_ledger_policy",
"CH:swiss_bundle":"complete_current_source_binding_and_same_national_generation",
"CH:ecarup_coordinate":"fresh_ecarup_raw_and_same_generation_owner",
"FR:izivia_fast":"fresh_irve_pan_pricing_input_and_complete_tariff_scope",
"FR:treated_reliability":"current_production_registry_cli_and_verified_source_inputs",
"FR:waat_monta_public":"live_shared_map_parity_and_detail_scope",
"GB:midhope_verified":"renewed_exact_station_tariff_evidence_not_operator_wide",
"UK:validated_open_feeds":"bounded_live_feed_proof_and_manual_price_watch",
"FR:electroverse_status":"supplier_quota_unknown_no_status_requests"}
def receipt(sid):
    return json.loads((ROOT/S[sid]["evidence"]).read_bytes())
def files(r):
    return {f["path"]:f["sha256"] for f in r.get("files",r.get("sourceFiles",[]))}
def no_secrets():
    return {k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
def run_guard(command,env,**kw):
    return subprocess.run(command,env=env,**kw)
def verify_namespace(path):
    p=Path(path);need(not p.is_absolute() and ".." not in p.parts,"unsafe_input")
    return p
def index_registry(base):
    """Match exact paths, never names or operator guesses; installed is a config fact, not freshness."""
    by=collections.defaultdict(list)
    for sid,spec in S.items():
        try:r=receipt(sid)
        except (OSError,ValueError,KeyError,TypeError):continue
        for p,d in files(r).items():
            by[p].append({"source":sid,"signedSha256":d,"configured":sid in base or sid.replace(":","_") in base,"acquisitionKind":r.get("acquisitionKind")})
    return by
def coverage(required,by,exclude):
    result={}
    for p,d in sorted(required.items()):
        verify_namespace(p)
        opts=[x for x in by.get(p,[]) if x["source"] not in exclude]
        result[p]={"signedSha256":d,"configuredCandidates":[x["source"] for x in opts if x["configured"]],
                   "exactHistoricalCandidates":[x["source"] for x in opts if x["signedSha256"]==d],
                   "allCandidates":[x["source"] for x in opts]}
    return {"paths":result,"required":len(result),"withConfiguredCandidate":sum(bool(v["configuredCandidates"]) for v in result.values()),"missingConfigured":[k for k,v in result.items() if not v["configuredCandidates"]],"currentGenerationVerified":False}
def explicit_binding(input_root,bindings,required):
    """Stage exact verified parents; no checkout/archive fallback. Multiple owners or missing inputs fail closed."""
    need(not input_root.exists(),"new_binding_directory")
    need(set(bindings)==set(required),"binding_incomplete")
    staged=[]
    for path,b in bindings.items():
        p=verify_namespace(path);source,spec,expected=b
        state=verified_state(source,spec)
        file=state/p
        need(file.is_file() and sha(file.read_bytes())==expected,"binding_hash")
        staged.append((p,file))
    input_root.mkdir()
    for p,f in staged:
        dest=input_root/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,dest)
def exercise_binding(root,sid,state,r):
    """Check exact parent selection with the signed receipt, plus fail-closed missing/tampered cases."""
    bundle=root/"parent";bundle.mkdir();stage=bundle/"staged";shutil.copytree(state,stage)
    seal(bundle,S[sid],stage,parent_sha=None)
    d=files(r);paths={p:h for p,h in d.items() if p==S[sid]["output_file"]}
    need(bool(paths),"primary_signed_path")
    b={p:(bundle,S[sid],h) for p,h in paths.items()}
    explicit_binding(root/"bound",b,paths)
    need(all(sha((root/"bound"/p).read_bytes())==h for p,h in paths.items()),"binding_exact")
    try:explicit_binding(root/"missing",{},paths)
    except ValueError:pass
    else:raise ValueError("missing_binding_admitted")
    s=verified_state(bundle,S[sid]);p=next(iter(paths));raw=(s/p).read_bytes()
    try:
        (s/p).write_bytes(raw+b" ")
        try:explicit_binding(root/"tampered",b,paths)
        except ValueError:pass
        else:raise ValueError("tampered_binding_admitted")
    finally:(s/p).write_bytes(raw)
    need(not (root/"missing").exists() and not (root/"tampered").exists(),"partial_binding_admitted")
    return {"explicitSignedBinding":True,"missingAndTamperedRejected":True}
def validate_signed(sid,state,env):
    spec=S[sid]
    code="import importlib,sys; from pathlib import Path; m=importlib.import_module('v9_rebuild.'+sys.argv[1]); m.validate_output(Path(sys.argv[2]),*sys.argv[3:])"
    args=[spec["method"]] if spec["module"] in ("cwd_script","swiss_move") else []
    p=subprocess.run([sys.executable,"-c",code,spec["module"],str(state),*args],cwd=ROOT,env=env,capture_output=True,text=True,timeout=420)
    result={"returnCode":p.returncode,"exceptionTypes":sorted(set(re.findall(r"^([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)):",p.stderr,re.M)))}
    need(p.returncode==0,"signed_validator_failed")
    return result
def ecarup(root,pin,d,env):
    """Actual owner -> coordinate -> finalization, and EWO on one raw and one national pin."""
    root.mkdir();proofs={};sid="CH:ecarup_owner";rawroot=root/"raw"
    rec=signed(sid,rawroot);raw=rawroot/RAW;digest=sha(raw.read_bytes())
    ee=dict(env,TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=d)
    owner=root/"owner";coord=root/"coordinate"
    for sid,name,out,prev in [("CH:ecarup_owner","swiss_ecarup_owner",owner,None),("CH:ecarup_coordinate","swiss_ecarup_coordinate",coord,owner),("CH:ewo_ecarup","swiss_ewo",root/"ewo",None)]:
        try:
            out.mkdir();p=out/RAW;p.parent.mkdir(parents=True);shutil.copy2(raw,p);(out/"docs").mkdir()
            if prev:
                exact=Path(cwd_script.METHODS["swiss_ecarup_owner"][1])
                shutil.copy2(prev/exact,out/exact)
            code="import sys; from pathlib import Path; from v9_rebuild.cwd_script import validate_output; validate_output(Path(sys.argv[1]),sys.argv[2])"
            script=ROOT/cwd_script.METHODS[name][0]
            rr=subprocess.run([sys.executable,str(script)],cwd=out,env=ee,capture_output=True,text=True,timeout=420)
            need(rr.returncode==0,"ecarup_rebuild_failed")
            rr=subprocess.run([sys.executable,"-c",code,str(out),name],env=ee,cwd=ROOT,capture_output=True,text=True,timeout=180)
            need(rr.returncode==0,"ecarup_validator_failed")
            need(sha(p.read_bytes())==digest and sha(pin.read_bytes())==d,"ecarup_parent_mutated")
            proofs[sid]={"status":"same_parent_execution_pass","rawSha256":digest,"nationalSha256":d,"signedRawArtifactId":rec["artifactId"],"artifactSetSha256":artifact_digest(out)[0],"freshAcquisition":False}
        except Exception as e:proofs[sid]={"status":"blocked",**err(e)}
    try:
        need(proofs["CH:ecarup_coordinate"]["status"]=="same_parent_execution_pass","coordinate_parent_required")
        out=root/"final"
        code="import sys; from pathlib import Path; from v9_rebuild.swiss_ecarup_finalizer import run; run(Path(sys.argv[1]),Path(sys.argv[2]))"
        rr=subprocess.run([sys.executable,"-c",code,str(out),str(coord)],env=ee,cwd=ROOT,capture_output=True,text=True,timeout=420)
        need(rr.returncode==0,"ecarup_finalizer_failed")
        proofs["CH:ecarup_finalization"]={"status":"same_parent_execution_pass","rawSha256":digest,"nationalSha256":d,"coordinateSetSha256":artifact_digest(coord)[0],"artifactSetSha256":artifact_digest(out)[0],"freshAcquisition":False}
    except Exception as e:proofs["CH:ecarup_finalization"]={"status":"blocked",**err(e)}
    return proofs
def chain_closeout(sid,root,env):
    module={"CH:ebs_closeout":swiss_ebs_closeout,"CH:plenitude_closeout":swiss_plenitude_closeout,"CH:swiss_integration":swiss_integration}[sid]
    parent=PARENTS[sid][0];stage=root/"parent";r=signed(parent,stage);old=artifact_digest(stage)
    dest=root/"child"
    code="import importlib,sys; from pathlib import Path; m=importlib.import_module('v9_rebuild.'+sys.argv[1]); m.run(Path(sys.argv[2]),Path(sys.argv[3]))"
    rr=subprocess.run([sys.executable,"-c",code,S[sid]["module"],str(dest),str(stage)],env=env,cwd=ROOT,capture_output=True,text=True,timeout=600)
    need(rr.returncode==0,"closeout_rebuild_failed")
    need(artifact_digest(stage)==old,"closeout_parent_mutated")
    return {"status":"explicit_parent_replay_pass","parent":parent,"parentArtifactId":r["artifactId"],"parentSetSha256":old[0],"childSetSha256":artifact_digest(dest)[0],"freshAcquisition":False}
def specific(sid,state,r,by,root,env):
    if sid=="CH:swiss_bundle":
        manifest=json.loads((state/"input-manifest.json").read_bytes());need(manifest["source"]=="CH:swiss_bundle_inputs","bundle_input_identity")
        required=manifest["files"];need(set(required)==swiss_bundle.allowed_inputs(),"complete_swiss_required_paths")
        return {"status":"current_binding_inventory","bindingCoverage":coverage(required,by,{sid,"CH:swiss_integration"}),"sameGenerationRequired":True}
    if sid=="FR:canonical":
        q=france_canonical.validate_output(state)
        paths=[x["sourcePath"] for k in ("regionalCoverageSources","operatorDirectSources","stationVerifications") for x in q[k]]
        required={p:sha((state/p).read_bytes()) for p in paths+[str(france_canonical.LEDGER)]}
        return {"status":"current_binding_inventory","bindingCoverage":coverage(required,by,{sid,"FR:treated_reliability"}),"currentIrveRequired":True}
    if sid=="FR:treated_reliability":
        q=json.loads((state/france_treated_audit.MANIFEST).read_bytes())
        return {"status":"current_binding_inventory","bindingCoverage":coverage(q["inputSha256"],by,{sid}),"productionRegistryRequired":True}
    if sid=="FR:atlante_fr_it":
        docs={k:json.loads(gzip.decompress((state/p).read_bytes())) for k,p in atlante_fr_it.OUTPUTS.items()}
        merged=make_unified(docs);validate_unified(merged)
        need(all(country_view(merged,k)==v for k,v in docs.items()),"atlante_lossless")
        return {"status":"unified_semantic_parity_pass","countries":{k:len(v["locations"]) for k,v in docs.items()},"singlePayloadSha256":sha(json.dumps(merged,sort_keys=True).encode()),"cliRuntimeParityPending":True}
    if sid=="FR:bump_tariffs":
        p=bump_tariffs.validate_output(state);return {"status":"direct_tariff_scope_pass","directOnly":p["graphql"]["scope"]["directCpoOnly"],"roamingIncluded":p["graphql"]["scope"]["roamingIncluded"],"stationCount":len(p["tcc"]["stations"]),"boundedLiveJob":"live-bump"}
    if sid=="UK:validated_open_feeds":
        p=uk_open_feeds.validate_output(state)
        manual=[(s["name"],t["id"]) for s in p["sources"] for t in s["tariffs"] if t.get("tcc_manual_exact_override") or t.get("tcc_current_direct_tariff")]
        return {"status":"feed_scope_and_manual_price_inventory","feeds":len(p["sources"]),"manualPriceCount":len(manual),"manualPriceIds":manual,"boundedLiveJob":"live-uk","unverifiedManualPricesNeverAdmitted":True}
    if sid=="BE:final_gap_archive":
        q=belgium_gap_archive.validate_output(state)
        return {"status":"archive_disposition_candidate","historicalOnly":True,"currentNapRequiredForNewReconciliation":True,"notAScheduledCollection":True}
    if sid=="GB:midhope_verified":
        q=uk_midhope.validate_output(state)
        return {"status":"exact_station_archive_only","historicalProof":str(uk_midhope.PROOF),"operatorWidePriceProhibited":True}
    if sid=="FR:izivia_fast":
        path=str(izivia_fast.NATIONAL);d=files(r)
        return {"status":"current_input_binding_inventory","bindingCoverage":coverage({path:d[path]},by,{sid}),"nationalPanPricingInput":path}
    if sid in ("CH:cci_move","CH:soc_move","CH:mmn_move"):
        required={str(p):files(r)[str(p)] for p in swiss_move.INPUTS}
        return {"status":"renewed_move_price_binding_inventory","bindingCoverage":coverage(required,by,{sid}),"archiveNotFreshPrice":True}
    if sid=="FR:electroverse_status":
        return {"status":"deferred_quota","actualStatusRequests":0,"tariffRenewalIndependent":True,"quota":None}
    if sid=="FR:waat_monta_public":
        from scripts.v9_global_after_electroverse import waat
        return waat(root/"shared-fixture",env)
    if sid in ("CH:ebs_closeout","CH:plenitude_closeout","CH:swiss_integration"):
        return chain_closeout(sid,root,env)
    if sid in ("CH:ail_emoti","CH:iwb_basel","CH:ebs_ecarup","CH:cpi_finalization","CH:easy_closeouts"):
        d=files(r)
        required={p:h for p,h in d.items() if p.startswith(("docs/","data/")) and p!=S[sid]["output_file"]}
        return {"status":"renewal_input_inventory","bindingCoverage":coverage(required,by,{sid}),"archiveNotFreshPrice":True}
    return {"status":"same_generation_chain_required"}
def audit(out,plan,git):
    a=plan["allRemainingAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==100 and old["supplierCalls"]==0 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==35,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("electra-audit-candidate.json"))
        prior_yaml=z.read("v9-scheduled-electra-audit-reviewed.yml")
        need(sha(prior_yaml)==prev["candidateSha256"] and prev["sources"]==["FR:electra_residual_audit"] and prev["status"]=="PASS","installed_delta")
    base=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml");need(base.encode()==prior_yaml,"installed_exact")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    write(out/"installed/FR_electra_residual_audit.json",rows.pop("FR:electra_residual_audit"))
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(rows)==34 and len(active)==26 and active==set(GATES)==set(a["sources"]),"remaining_scope")
    by=index_registry(base)
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        (guard/"deny.cjs").write_text("const net=require('node:net'); const dns=require('node:dns');const deny=()=>{throw new Error('offline_network_forbidden')};net.Socket.prototype.connect=deny;net.connect=deny;net.createConnection=deny;dns.lookup=deny;dns.resolve=deny;")
        env=no_secrets();env["PYTHONPATH"]=str(guard)+os.pathsep+str(ROOT)+os.pathsep+str(ROOT/"scripts");env["NODE_OPTIONS"]="--require="+str(guard/"deny.cjs")
        probe=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
        need(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
        n=root/"national";n.mkdir();pin,m=national(n);d=m["sha256"]
        suites={};wanted=sorted({x for s in active for x in SUITES["suites"][s]})
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            jobs={pool.submit(test,s,guard):s for s in wanted}
            for job in concurrent.futures.as_completed(jobs):
                s=jobs[job]
                try:suites[s]=job.result()
                except Exception as e:suites[s]={"status":"FAIL",**err(e)}
                write(out/"suites"/(s+".json"),suites[s])
        try:chainproof=ecarup(root/"ecarup",pin,d,env)
        except Exception as e:chainproof={s:{"status":"blocked",**err(e)} for s in ("CH:ecarup_owner","CH:ecarup_coordinate","CH:ecarup_finalization","CH:ewo_ecarup")}
        def one(sid):
            folder=root/sid.replace(":","_");folder.mkdir()
            check={"status":"blocked","gate":GATES[sid],"parents":PARENTS.get(sid,[]),"freshAcquisition":False,"recurringQualification":False,
                   "suiteResults":[suites[x] for x in SUITES["suites"][sid]]}
            # Continue source-specific work despite unrelated fixture regression.
            try:
                stage=folder/"signed";r=signed(sid,stage)
                check.update(receiptId=r["artifactId"],receiptKind=r.get("acquisitionKind"),artifactSetSha256=r["artifactSetSha256"])
                ee=dict(env)
                if sid in ("CH:ecarup_owner","CH:ecarup_coordinate","CH:ewo_ecarup","CH:ecarup_finalization"):
                    ee.update(TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=d)
                if sid=="FR:electroverse_status":
                    # Status state has a different validator; suite covers the exact status contract.
                    check["validation"]={"status":"status_suites_only"}
                else:
                    check["validation"]=validate_signed(sid,stage,ee)
                if sid in chainproof:check["specific"]=chainproof[sid]
                else:check["specific"]=specific(sid,stage,r,by,folder,ee)
                # Independent exact-parent binder for every normal collection object.
                if S[sid]["output_file"] in files(r):
                    b=folder/"bind-test";b.mkdir();check["binding"]=exercise_binding(b,sid,stage,r)
                need(artifact_digest(stage)[0]==r["artifactSetSha256"],"signed_parent_mutation")
                check["status"]="contract_gate_identified" if all(x["status"]=="PASS" for x in check["suiteResults"]) and check["specific"].get("status")!="blocked" else "regression_or_binding_blocked"
            except Exception as e:check.update(**err(e))
            return check
        for sid in sorted(active):
            try:q=one(sid)
            except Exception as e:q={"status":"blocked","gate":GATES[sid],**err(e)}
            rows[sid].update(allRemainingQualification=q,newExecution=True)
            write(out/"individual"/(sid.replace(":","_")+".json"),rows[sid])
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":101,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":34,"activeRemaining":26,"installed":101,"newExecutions":26,
        "outcomes":{s:rows[s]["allRemainingQualification"]["status"] for s in sorted(active)},
        "gates":GATES,"liveJobs":["live-bump","live-uk"],"supplierCalls":0,"publication":False})
