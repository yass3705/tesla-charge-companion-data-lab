#!/usr/bin/env python3
"""Exhaustiveness review and actual scheduled-receipt replay, without collection."""
import collections,gzip,json,os,subprocess,sys
from pathlib import Path
from scripts.v9_global_closure import gh,sha,write
from scripts.v9_g2_final_six_batch import need
from scripts.v9_g2_finish_chat import open_pin
from scripts.v9_g2_recurring_derived import (unpack_state,verify_state,read_json,digest_paths,derive,update_operators,
    component_bindings,receipt_history,get_raw,compatible,json_payload)
from scripts.v9_global_import_transport import eligible_run,routes
from v9_rebuild.orchestrator import read_sources
ROOT=Path(__file__).resolve().parents[1]
def audited_receipts(p):
    r=gh("actions/runs/"+str(p["runId"]));j=gh("actions/jobs/"+str(p["jobId"]))
    need(eligible_run(r) and r["head_sha"]==p["headSha"] and j["run_id"]==r["id"] and j["head_sha"]==r["head_sha"] and j["name"]=="prepare-import-inputs" and j["conclusion"]=="success","prepared_origin")
    with open_pin(p) as z:
        a=json.loads(z.read("result.json"))
        need(a["runId"]==r["id"] and a["sourceHead"]==r["head_sha"] and not a["publication"] and not a["runtimeAdmission"] and not a["unmappedProducerDefinitions"],"prepared_scope")
        q=[]
        for sid,v in a["rows"].items():
            if v["status"]!="verified_import_input":continue
            f=v["receipt"];need(f==json.loads(z.read("receipts/"+sid.replace(":","_")+".json")) and f["sourceId"]==sid and f["technicalValidation"]=="PASS","receipt")
            q.append(f)
    return r,q
def check_entrypoints():
    env=dict(os.environ);env.pop("PYTHONPATH",None)
    for s in ("v9_g2_recurring_derived","v9_g2_general_import"):
        subprocess.run([sys.executable,"-m","scripts."+s,"--help"],cwd=ROOT,env=env,check=True,timeout=90,capture_output=True)
def inventory(a):
    with open_pin(a["inventory"]) as z:
        inv=json.loads(z.read("summary.json"))
    with open_pin(a["batch"]) as z:
        old=json.loads(z.read("result.json"))
    g={v["operator"]:v for v in old["rows"]};excluded=old["notPackaged"]
    need(set(g).isdisjoint(excluded) and set(g)|set(excluded)==set(inv["familyCandidates"]),"all_inventory_families_partitioned")
    known=json.loads((ROOT/"migration/v9/g2-multicountry-inventory-request.json").read_bytes())["knownFamilies"]
    comp=json.loads((ROOT/"docs/v9-rebuild/evidence/renewal-20261128/g2-multicountry-composite-46316868819.json").read_bytes())
    return inv,g,excluded,sorted(set(known)-set(inv["familyCandidates"])),comp["dispositions"]
def component_report(state,groups,active):
    ops=read_json(state/"operator-map.json");need(set(ops)==set(groups),"all_seventeen")
    bs=read_json(state/"operator-evidence/receipt-bindings.json")["bindings"];m=collections.defaultdict(set)
    for b in bs:
        if b.get("kind") not in ("inventory_only","separate_native_contract") and b.get("sourceId"):m[(b["family"],b["path"])].add(b["sourceId"])
    sm={k:next(iter(v)) for k,v in m.items() if len(v)==1}
    sm[("ubitricity","data/operator_direct/ubitricity_nl_payg_exact_overlay.json")]="NL:dotnl"
    report={}
    for op,file in sorted(ops.items()):
        raw=(state/"operators"/file).read_bytes();d=json.loads(gzip.decompress(raw))
        row={"file":file,"sha256":sha(raw),"historicalCandidateCountries":groups[op]["candidateCountries"],"bindingRows":[],"otherComponents":[]}
        if op=="atlante":
            row["bindingRows"].append({"source":"FR:atlante_fr_it","active": "FR:atlante_fr_it" in active,"path":"data/national/atlante_direct_fr_it.json.gz","countryScope":d["countries"]})
            row["otherComponents"].append({"role":"separate official reference not price duplicate","path":"data/operator_direct/atlante_official_france.json","disposition":"native contract separate; preserve provenance and runtime parity"})
        else:
            bound=list(component_bindings(d,op,sm))
            for c,parent,key,sid,path,old in bound:
                row["bindingRows"].append({"source":sid,"path":path,"active":sid in active,"componentRole":c["role"],"country":parent[key].get("country"),"dataset":parent[key].get("dataset"),"proof":old.get("renewalReceipt")})
            for c in d["components"]:
                if not isinstance(c,dict):continue
                if not any(x[0] is c for x in bound):
                    p=c.get("provenance",{});p=p if isinstance(p,dict) else {}
                    row["otherComponents"].append({"role":c.get("role"),"path":p.get("originalPath"),"countries":c.get("candidateCountries",c.get("countryCounts")),"disposition":"preserved historical or scope reference; no current exact binding, never infer from brand"})
            # Audit each nested country/role even where one sibling already has a binding.
            for c in d["components"]:
                v=c.get("payload")
                if not isinstance(v,dict):continue
                for country,parts in v.get("countryComponents",{}).items():
                    for role,payload in parts.items():
                        if any(b[1] is parts and b[2]==role for b in bound):continue
                        p=v.get("provenanceByCountry",{}).get(country,{})
                        proof=p.get(role,p)
                        if not isinstance(proof,dict):proof={}
                        row["otherComponents"].append({"role":role,"country":country,"source":proof.get("sourceId"),"sourceActive":proof.get("sourceId") in active,"path":proof.get("originalPath"),"fileProofs":proof.get("files",[]),"disposition":"explicit nested historical/derived component without exact renewable path; preserve scope"})
                for country,payload in v.get("countryPayloads",{}).items():
                    if any(b[1] is v["countryPayloads"] and b[2]==country for b in bound):continue
                    p=v.get("provenanceByCountry",{}).get(country,{})
                    row["otherComponents"].append({"country":country,"role":"countryPayload","source":p.get("sourceId"),"sourceActive":p.get("sourceId") in active,"path":p.get("originalPath"),"disposition":"explicit country payload without exact renewable path; preserve scope"})
            if op=="powerdot":
                part=[c["payload"] for c in d["components"] if c.get("role")=="historical_scope_requires_country_check"];need(len(part)==1,"powerdot_unique_historical_scope")
                co=collections.Counter((x.get("networkCountryCode"),(x.get("location") or {}).get("countryCode")) for x in part[0]["chargers"])
                row["powerdotHistoricalCountryCounts"]={str(k):v for k,v in co.items()}
                row["powerdotBelgiumHistoricalPdcRefs"]=sum(len(x.get("irvePdcIds",[])) for x in part[0]["chargers"] if x.get("networkCountryCode")=="BE")
                need(any(x["source"]=="FR:powerdot_official" and x["active"] for x in row["bindingRows"]),"powerdot_fr_exact_active")
        report[op]=row
    return report
def audit(out,plan,git):
    check_entrypoints()
    a=plan["multicountryFinalAudit"];inv,groups,excluded,absent,extra=inventory(a)
    seed=out/"replay"
    with open_pin(a["seed"]) as z:m=unpack_state(z,seed)
    receipts=[];runs=[]
    for p in a["prepared"]:
        r,q=audited_receipts(p);runs.append(r);receipts.extend(q)
    need(len(receipts)==8 and len({q["sourceId"] for q in receipts})==8,"eight_actual_receipts")
    producer_routes,unknown=routes(git("show",plan["base"]+":.github/workflows/v9-scheduled.yml"))
    active={v["source"] for v in producer_routes.values()}
    need(not unknown,"all_scheduled_producers_mapped")
    # Verify live history API against the exact five artifact receipts, rather
    # than fetching suppliers or simulating network activity.
    history=receipt_history(runs[0],m["meta"]);need({(q["sourceId"],q["artifactId"]) for q in receipts}<={(q["sourceId"],q["artifactId"]) for q in history},"actual_receipt_history")
    before=component_report(seed/"state",groups,active)
    result=derive(seed,history,dict(m["meta"],appliedReceipts=sorted(q["artifactId"] for q in history)))
    verify_state(seed)
    after=component_report(seed/"state",groups,active)
    target=[b for b in after["ubitricity"]["bindingRows"] if b["source"]=="NL:dotnl" and b["path"].endswith("ubitricity_nl_payg_exact_overlay.json")]
    need(len(target)==1 and target[0]["active"] and target[0]["proof"]["artifactId"]==15541727317,"new_ubitricity_exact_scheduled_binding")
    # Verify all 17 surviving envelopes and repeat receipts without rollback.
    snapshot=digest_paths(seed/"state");replay=update_operators(seed/"state",history)
    need(not replay["changed"] and snapshot==digest_paths(seed/"state"),"operator_idempotence")
    write(out/"multicountry-coverage.json",{"inventoryFamilyCount":len(inv["familyCandidates"]),"inventoryFileCount":inv["fileCount"],"registryCount":inv["registryCount"],"nonPackaged":excluded,"knownNamesWithoutDedicatedEvidence":absent,"compositeDispositions":extra,"before":before,"after":after,"allFamilyResults":result["operators"],"firstActualReceiptRuns":[r["id"] for r in runs],"receipts":[{"source":q["sourceId"],"runId":q["runId"],"artifactId":q["artifactId"]} for q in history],"publication":False,"runtimeAdmission":False})
    # Explicit unbound components remain reviewable; no assertion of fresh
    # country-wide coverage or of complete runtime admission.
    write(out/"summary.json",{"status":"multicountry_inventory_and_actual_receipt_replay_verified","candidateFamilies":len(after),"inventoryFamilies":len(inv["familyCandidates"]),"inventoryExcluded":len(excluded),"knownAbsent":absent,"actualPreparedInputs":len(receipts),"historyReceipts":len(history),"operatorChanged":result["operators"]["changed"],"operatorBlocked":result["operators"]["blocked"],"nlUbitricityBinding":"verified_exact_receipt","powerdotCountryCounts":after["powerdot"]["powerdotHistoricalCountryCounts"],"statePaths":len(verify_state(seed)["files"]),"moduleEntrypointsWithoutPYTHONPATH":"PASS","idempotentReplay":True,"supplierCalls":0,"publication":False,"runtimeAdmission":False,"strictG2Pass":False})
