#!/usr/bin/env python3
"""Repair nine shared projections and implement reusable verified-input chains."""
import collections,json,os,sys,subprocess,tempfile,shutil,concurrent.futures
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts"),str(ROOT/"tests")]
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err,restore_parent,no_network_runner
from scripts.v9_global_recurring_chains import national
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_global_operational_renewal import candidate,normalized,S,git
from scripts.v9_swiss_shared_projection import project,ROUTES
from scripts.v9_verified_renewal_inputs import verified_state,seal,fixed_continuation,derived
from v9_rebuild.orchestrator import artifact_digest
from v9_rebuild.cwd_script import validate_output
from v9_rebuild import france_fixed_core,spain_fixed_core
import test_v9_france_fixed_core as frtest
import test_v9_spain_fixed_core as estest
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
P=json.loads((D/"global-operational-repair-20261130.json").read_bytes())
def rejection(fn,code):
    try:fn()
    except (ValueError,OSError,KeyError,TypeError) as e:
        need(code is None or str(e)==code,"wrong_rejection")
    else:raise ValueError("invalid_generation_accepted")
def swiss(out,rows,base,tmp,pin,m):
    generation=project(tmp/"projection",pin,m["sha256"],ROUTES)
    write(out/"swiss-projection-generation.json",generation)
    selected=[]
    for sid in ROUTES:
        r=rows[sid];r.update(status="projection_contract_blocked",execution=generation["rows"][sid],newExecution=True)
        if r["execution"]["status"]!="ok":continue
        try:
            spec=S[sid];stage=tmp/(sid.replace(":","_")+"-signed");stage.mkdir()
            rec=restore_receipt(spec["evidence"],stage)
            need(rec["sourceId"]==sid and rec["technicalValidation"]=="PASS","source_receipt")
            folder=tmp/"projection"/sid.replace(":","_")
            with patch.dict(os.environ,TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=m["sha256"]):
                new=verified_state(folder,spec)
                validate_output(stage,spec["method"]);validate_output(new,spec["method"])
                f=spec["output_file"]
                need(normalized(json.loads((stage/f).read_bytes()))==normalized(json.loads((new/f).read_bytes())),"projection_semantic_parity")
                path=new/f;raw=path.read_bytes()
                try:
                    path.write_bytes(raw+b"tamper")
                    rejection(lambda:verified_state(folder,spec),"collection_primary_sha")
                finally:path.write_bytes(raw)
                verified_state(folder,spec)
            r.update(status="shared_national_projection_candidate_pass",historicalArtifactId=rec["artifactId"],nationalSha256=m["sha256"],tamperRejected=True,freshTariffProof=False)
            selected.append(sid)
        except Exception as e:r.update(**err(e))
    if selected:
        try:write(out/"swiss-projection-candidate.json",candidate(out,selected,base))
        except Exception as e:
            for sid in selected:rows[sid].update(status="candidate_generation_blocked",**err(e))
def fixed(sid,tmp):
    module,test=(france_fixed_core,frtest) if sid.startswith("FR:") else (spain_fixed_core,estest)
    spec=S[sid];tmp.mkdir()
    parent=tmp/"parent";parent.mkdir();stage=parent/"staged";stage.mkdir()
    rec=restore_receipt(spec["evidence"],stage)
    need(rec["sourceId"]==sid and rec["technicalValidation"]=="PASS","signed_seed")
    module.validate_output(stage)
    need(artifact_digest(stage)[0]==rec["artifactSetSha256"],"signed_seed_digest")
    seal(parent,spec,stage,parent_sha=None)
    fixture=tmp/"fixture";fixture.mkdir();_,pages=test.seeds_and_pages(fixture)
    if sid.startswith("FR:"):pages["stations-e.com"]=pages["stations-e.com"].replace("0,54","0,59")
    a,report=fixed_continuation(tmp/"next",spec,module,parent,test.runner_for(pages))
    b,second=fixed_continuation(tmp/"following",spec,module,tmp/"next",test.runner_for(pages))
    need(all(r["status"]=="unchanged" for r in report["results"]+second["results"]),"continuation_not_unchanged")
    for folder in (tmp/"next",tmp/"following"):
        state=verified_state(folder,spec);history=state/"data/tariff_history"
        need(not history.exists() or not list(history.iterdir()),"duplicate_history")
    f=verified_state(tmp/"next",spec)/module.DATA[0];raw=f.read_bytes()
    try:
        f.write_bytes(raw+b"tamper")
        rejection(lambda:fixed_continuation(tmp/"rejected",spec,module,tmp/"next",test.runner_for(pages)),"collection_set_integrity")
    finally:f.write_bytes(raw)
    need(not (tmp/"rejected").exists(),"invalid_parent_created_output")
    return {"status":"fixed_continuation_two_generations_pass","initialArtifactId":rec["artifactId"],"firstSetSha256":a["artifact_set_sha256"],"secondSetSha256":b["artifact_set_sha256"],"tamperRejected":True,"freshAcquisition":False,"recurringArtifactSelectionRequired":True}
def chain(sid,parent,tmp,pin,m):
    tmp.mkdir();guard=tmp/"offline";guard.mkdir()
    (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
    env=dict(os.environ,PYTHONPATH=str(guard)+os.pathsep+os.environ.get("PYTHONPATH",""))
    t=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
    need(t.returncode!=0 and "offline_network_forbidden" in t.stderr,"network_guard")
    with patch.dict(os.environ,TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=m["sha256"],TCC_OFFLINE_GUARD=str(guard)):
        proof,state=restore_parent(parent,tmp/"parent")
        a=derived(tmp/"child",S[sid],S[parent],tmp/"parent",no_network_runner)
        if a["status"]!="ok":return {"status":"derived_execution_blocked","execution":a,"parentProof":proof}
        f=next(p for p in state.rglob("*") if p.is_file());raw=f.read_bytes()
        try:
            f.write_bytes(raw+b"tamper")
            rejection(lambda:derived(tmp/"rejected",S[sid],S[parent],tmp/"parent",no_network_runner),None)
        finally:f.write_bytes(raw)
        need(not (tmp/"rejected").exists(),"invalid_parent_created_output")
    return {"status":"derived_binding_execution_pass","execution":a,"parentProof":proof,"tamperRejected":True,"recurringParentAcquisitionRequired":True}
def work(sid,parent,tmp,pin,m):
    try:
        r=fixed(sid,tmp) if parent is None else chain(sid,parent,tmp,pin,m)
    except Exception as e:r={"status":"implementation_execution_blocked",**err(e)}
    return sid,r
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
    base=git("show",P["base"]+":.github/workflows/v9-scheduled.yml")
    a=P["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))["rows"]
        need(len(old)==len({r["source"] for r in old})==62,"scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in old),"individual_equality")
    rows={r["source"]:dict(r,newExecution=False) for r in old}
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t);pin,m=national(tmp)
        swiss(out,rows,base,tmp,pin,m)
        tasks={**{s:None for s in P["fixed"]},**P["derived"]}
        with concurrent.futures.ProcessPoolExecutor(max_workers=3) as pool:
            futures={pool.submit(work,s,p,tmp/("test-"+s.replace(":","_")),pin,m):s for s,p in tasks.items()}
            for future in concurrent.futures.as_completed(futures):
                sid=futures[future]
                try:_,result=future.result()
                except Exception as e:result={"status":"worker_failed",**err(e)}
                rows[sid].update(result,newExecution=True)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    need(len(rows)==62 and sum(x["newExecution"] for x in rows.values())==len(ROUTES)+len(P["fixed"])+len(P["derived"]),"accounting")
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":73,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":62,"newExecutions":sum(x["newExecution"] for x in rows.values()),"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))
