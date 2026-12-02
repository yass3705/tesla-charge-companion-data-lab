#!/usr/bin/env python3
"""Read-only derived Data Lab candidates from sealed receipts and last verified state.

The recurring job does not acquire tariffs, does not promote to Production and never
interprets a historical input as a fresh observation. No automatic git writes.
"""
import argparse,collections,copy,gzip,json,os,re,shutil,tempfile
from pathlib import Path
import yaml
from scripts.v9_global_closure import gh,sha,write,safe_path,REPO_ID
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_g2_finish_chat import open_pin,collect,prepared,select_fr,select_ch,stage_path,emit_candidate
from scripts.v9_global_parent_chains import err
from scripts.v9_global_import_transport import eligible_run,fetch_workflow
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_swiss_remaining_renewals import verify_national,PRODUCER
from scripts.v9_swiss_shared_projection import ROUTES
from v9_rebuild import france_canonical as fc,swiss_bundle as sb,swiss_integration as si
from scripts.atlante.extract_atlante import validate_unified
ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/"docs/v9-rebuild/evidence/renewal-20261128/global-electroverse-cycle-20261130.json"
STATE_ART="tcc-v9-derived-candidate-state"
PREP_ART="tcc-v9-prepared-import-inputs"
JOB="derive-import-candidates"
SEED_RUN_HEAD="84737d07785a621ca0820de83d24565b62b0f0fc"
IDENTITY_FIELDS=("schemaVersion","dataset","operator","country","countryCode","cpo","operatorId","partyId","providerId","network","tariffChannel")
def read_json(p):return json.loads(p.read_bytes())
def digest_paths(root):return {p.relative_to(root).as_posix():sha(p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}
def state_manifest(root,meta):
    data={"schemaVersion":1,"publication":False,"runtimeAdmission":False,"files":digest_paths(root/"state"),"meta":meta}
    write(root/"state-manifest.json",data);return data
def verify_state(root):
    m=read_json(root/"state-manifest.json");need(m["schemaVersion"]==1 and m["publication"] is False and m["runtimeAdmission"] is False,"state_contract")
    need(m["files"]==digest_paths(root/"state"),"state_file_set_or_digest")
    f=read_json(root/"state/fr-selection.json");c=read_json(root/"state/ch-selection.json")
    for key,sel in (("fr",f),("ch",c)):
        need({p:q["sha256"] for p,q in sel.items()}==digest_paths(root/"state"/key),"input_selection_integrity")
    need(set(c)==sb.allowed_inputs(),"ch_input_contract")
    return m
def unpack_state(z,out):
    need(not out.exists(),"new_state_directory");out.mkdir()
    prefix="" if "state-manifest.json" in z.namelist() else "bootstrap/"
    m=json.loads(z.read(prefix+"state-manifest.json"))
    need(m["schemaVersion"]==1 and m["files"],"state_manifest")
    for path,digest in m["files"].items():
        raw=z.read(prefix+"state/"+safe_path(path).as_posix());need(sha(raw)==digest,"state_payload_sha")
        stage_path(out/"state",path,raw)
    (out/"state-manifest.json").write_bytes(z.read(prefix+"state-manifest.json"))
    return verify_state(out)
def binding(q,f):return dict(q,fileSha256=f["sha256"])
def receipt_order(q):return (q.get("jobCompletedAt") or "",q["runId"],q["artifactId"])
def newer(q,old):
    if old.get("jobCompletedAt"):
        return receipt_order(q)>(old["jobCompletedAt"],old.get("runId",0),old.get("artifactId",0))
    return q["runId"]>old.get("runId",0)
def get_raw(path,q,f):
    need(q["technicalValidation"]=="PASS" and q["sourceId"] and q["publication"] is False and q["runtimeAdmission"] is False,"verified_receipt_only")
    raw,proof=collect(path,binding(q,f))
    proof.update(jobCompletedAt=q["jobCompletedAt"],producerCheckoutSha=q["producerCheckoutSha"],sourceArtifactSetSha256=q["artifactSetSha256"],currentTariffProved=False)
    return raw,proof
def compatible(old,new):
    need(isinstance(old,dict) and isinstance(new,dict),"component_json_object")
    for k in IDENTITY_FIELDS:
        if k in old:need(new.get(k)==old[k],"component_identity_or_schema")
def json_payload(path,raw):
    return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)
def owner_map(rows):
    fr={p:v["configured"][0] for p,v in rows["FR:canonical"]["exactWaatReview"]["paths"].items() if len(v.get("configured",[]))==1}
    fr["data/operator_direct/driveco_evse_tariffs.json"]="FR:driveco_evse"
    ch={p:v["configured"][0] for p,v in rows["CH:swiss_bundle"]["postWaatReview"]["paths"].items() if len(v.get("configured",[]))==1}
    ch["data/switzerland/powerup-monta-direct-tariffs.json"]="CH:powerup_closeout"
    return {"fr":fr,"ch":ch}
def bootstrap(out,plan):
    a=plan["chatFinalization"];v=plan["derivedRenewal"]["verified"]
    with open_pin(a["prior"]) as z:
        old=json.loads(z.read("global-results.json"));rows={r["source"]:r for r in old["rows"]}
    receipts={}
    for p in a["prepared"]:
        rr,_=prepared(p);receipts.update(rr)
    with open_pin(v) as z,tempfile.TemporaryDirectory() as t:
        t=Path(t);summary=json.loads(z.read("summary.json"));need(summary["operatorPackages"]==17 and summary["actualPreparedInputs"]==4 and not summary["publication"],"qualified_seed")
        old_sel=json.loads(z.read("aggregate-selection.json"));state=out/"state";state.mkdir()
        target,fr=select_fr(t/"fr",rows["FR:canonical"],receipts)
        bundle,_,ch=select_ch(t/"ch")
        for key,base,sel in (("fr",target,fr["selected"]),("ch",bundle,ch["selected"])):
            prior=old_sel["FR:canonical" if key=="fr" else "CH:swiss_bundle"]["selected"]
            need({p:r["sha256"] for p,r in sel.items()}=={p:r["sha256"] for p,r in prior.items()},"seed_selection_changed")
            for path,q in sel.items():
                source=base/safe_path(path)
                if key=="ch" and path==str(sb.NATIONAL):source=base/"input_snapshot"/sb.NATIONAL
                raw=source.read_bytes();need(sha(raw)==q["sha256"],"seed_exact_input")
                stage_path(state/key,path,raw)
            write(state/(key+"-selection.json"),sel)
        h=json.loads(z.read("operator-handoff.json"));ops={}
        for f in h["files"]:
            raw=z.read("operator-files/"+f["file"]);need(sha(raw)==f["sha256"] and len(raw)==f["bytes"],"seed_operator_sha")
            stage_path(state/"operators",f["file"],raw);ops[f["operator"]]=f["file"]
        for n in ("renewal-source-map.json","receipt-bindings.json","powergo-exact-scope-review.json","chargepoint-exact-scope-review.json"):
            stage_path(state/"operator-evidence",n,z.read("operator-files/"+n))
        write(state/"operator-map.json",ops);write(state/"owners.json",owner_map(rows))
        write(state/"dispositions.json",json.loads(z.read("disposition-register.json")))
    m=state_manifest(out,{"seedArtifact":v["artifactId"],"runId":0,"scanSince":"2026-12-01T19:00:00Z","appliedReceipts":[]})
    verify_state(out);return receipts
def update_fr(state,receipts):
    path=state/"fr-selection.json";sel=read_json(path);owners=read_json(state/"owners.json")["fr"];changed=[];blocked=[]
    for q in sorted(receipts,key=receipt_order):
        for f in q["files"]:
            p=f["path"]
            if p not in sel or owners.get(p)!=q["sourceId"] or not newer(q,sel[p]):continue
            try:
                raw,proof=get_raw(p,q,f)
                compatible(json_payload(p,(state/"fr"/p).read_bytes()),json_payload(p,raw))
                stage_path(state/"fr",p,raw);sel[p]=proof;changed.append(p)
            except Exception as e:blocked.append({"path":p,"source":q["sourceId"],**err(e)})
    write(path,sel);return {"changed":sorted(set(changed)),"blocked":blocked}
def national_generation(rid,receipts):
    r=gh("actions/runs/"+str(rid));need(eligible_run(r),"national_scheduled_origin")
    jobs=all_items(gh,f"actions/runs/{rid}/jobs?per_page=100","jobs");j,=[x for x in jobs if x["name"]=="swiss-shared-projection"]
    need(j["conclusion"]=="success" and j["head_sha"]==r["head_sha"] and j["run_id"]==rid,"national_job")
    body=yaml.load(fetch_workflow(r["head_sha"]),Loader=yaml.BaseLoader)
    need(body["jobs"]["swiss-shared-projection"]["steps"][0]["with"]["ref"]==PRODUCER,"national_producer_pin")
    arts=all_items(gh,f"actions/runs/{rid}/artifacts?per_page=100","artifacts");a,=[x for x in arts if x["name"]=="tcc-v9-swiss-national-generation"]
    with archive(rid,r["head_sha"],a["id"],a["digest"].split(":",1)[1],a["size_in_bytes"]) as z:
        raw=z.read("national/national.json");m=json.loads(z.read("national/manifest.json"));g=json.loads(z.read("projections/generation.json"))
        d=verify_national(raw,m,g,rid)
    need(g["status"]=="complete","complete_national_generation")
    by={q["sourceId"]:q for q in receipts if q["runId"]==rid}
    need(set(ROUTES)<=set(by),"all_same_run_projection_receipts")
    for sid in ROUTES:
        q=by[sid];v=g["rows"][sid]
        need(v["status"]=="ok" and v["nationalSha256"]==d and v["artifactSetSha256"]==q["artifactSetSha256"],"projection_generation_binding")
    return raw,d,a["id"],by
def same_run_proof(rid,name,file,jobname):
    r=gh("actions/runs/"+str(rid));need(eligible_run(r),"proof_scheduled_origin")
    jobs=all_items(gh,f"actions/runs/{rid}/jobs?per_page=100","jobs");j,=[x for x in jobs if x["name"]==jobname]
    need(j["conclusion"]=="success" and j["head_sha"]==r["head_sha"] and j["run_id"]==rid,"chain_job")
    arts=all_items(gh,f"actions/runs/{rid}/artifacts?per_page=100","artifacts");a,=[x for x in arts if x["name"]==name]
    with archive(rid,r["head_sha"],a["id"],a["digest"].split(":",1)[1],a["size_in_bytes"]) as z:
        need(set(z.namelist())=={file},"proof_archive_entries");p=json.loads(z.read(file))
    need(p["publication"] is False,"chain_no_publication")
    return p,a["id"]

def powerup_inputs(rid,d,national_aid,by):
    parent="CH:powerup_monta";terminal="CH:powerup_closeout"
    if not {parent,terminal}<=set(by):return {},{"status":"deferred_missing_complete_chain"}
    p,aid=same_run_proof(rid,"tcc-v9-powerup-chain-proof","chain-result.json","powerup-same-run-chain")
    need(p["mode"]=="powerup" and p["parent"]["runId"]==rid and p["parent"]["artifactId"]==national_aid,"powerup_parent")
    a,b=p["rows"][parent],p["rows"][terminal]
    need(a["status"]==b["status"]=="ok" and a["nationalSha256"]==d and a["artifactSetSha256"]==by[parent]["artifactSetSha256"]==b["parentSetSha256"] and b["artifactSetSha256"]==by[terminal]["artifactSetSha256"],"powerup_exact_chain")
    path="data/switzerland/powerup-monta-direct-tariffs.json"
    f,=[f for f in by[parent]["files"] if f["path"]==path];raw,_=get_raw(path,by[parent],f)
    q=by[terminal];f,=[f for f in q["files"] if f["path"]=="inputs/powerup-initial.json"];embedded,_=get_raw(f["path"],q,f)
    need(raw==embedded,"powerup_embedded_initial")
    f,=[f for f in q["files"] if f["path"]==path];raw,rec=get_raw(path,q,f);rec.update(chainProofArtifactId=aid,nationalSha256=d,freshTariffProof=False)
    return {path:(raw,rec)},{"status":"same_generation_terminal_verified","proofArtifactId":aid}

def ecarup_inputs(rid,d,national_aid,by):
    ids={"CH:ecarup_owner","CH:ecarup_coordinate","CH:ecarup_finalization","CH:ewo_ecarup"}
    if not ids<=set(by):return {},{"status":"deferred_missing_complete_chain"}
    p,aid=same_run_proof(rid,"tcc-v9-ecarup-generation-proof","proof.json","ecarup-shared-renewal")
    need(p["status"]=="complete" and p["nationalSha256"]==d and p["parent"]["artifactId"]==national_aid and p["parent"]["runId"]==rid,"ecarup_parent")
    for sid in ids:
        v=p["rows"][sid];need(v["status"]=="ok" and v["nationalSha256"]==d and v["rawSha256"]==p["rawSha256"] and v["artifactSetSha256"]==by[sid]["artifactSetSha256"],"ecarup_same_generation")
    paths={"data/switzerland/ecarup-owner-direct-tariffs.json":"CH:ecarup_finalization","data/switzerland/ecarup-owner-coordinate-safe-overlay.json":"CH:ecarup_finalization","data/switzerland/ewo-ecarup-direct-tariffs.json":"CH:ewo_ecarup"}
    result={}
    for path,sid in paths.items():
        q=by[sid];f,=[x for x in q["files"] if x["path"]==path];raw,rec=get_raw(path,q,f);rec.update(chainProofArtifactId=aid,nationalSha256=d);result[path]=(raw,rec)
    ebs="CH:ebs_ecarup";ebs_status="not_available"
    if ebs in by:
        try:
            e,eid=same_run_proof(rid,"tcc-v9-ebs-generation-proof","proof.json","ecarup-shared-renewal")
            need(e["status"]=="complete" and e["nationalSha256"]==d and e["rawSha256"]==p["rawSha256"] and e["parentSetSha256"]==by["CH:ecarup_owner"]["artifactSetSha256"] and e["artifactSetSha256"]==by[ebs]["artifactSetSha256"],"ebs_exact_chain")
            path="data/switzerland/ebs-ecarup-direct-tariffs.json";q=by[ebs];f,=[x for x in q["files"] if x["path"]==path];raw,rec=get_raw(path,q,f);rec.update(chainProofArtifactId=eid,nationalSha256=d);result[path]=(raw,rec);ebs_status="verified"
        except Exception as e:ebs_status="blocked"
    return result,{"status":"same_generation_terminal_verified","proofArtifactId":aid,"ebs":ebs_status}

def update_ch(state,receipts):
    path=state/"ch-selection.json";sel=read_json(path);owners=read_json(state/"owners.json")["ch"];changed=[];blocked=[];chains={}
    national=str(sb.NATIONAL);rids=sorted({q["runId"] for q in receipts if q["sourceId"] in ROUTES and q["runId"]>sel[national].get("runId",0)},reverse=True)
    for rid in rids[:1]:
        staged={};proofs={}
        try:
            raw,d,aid,by=national_generation(rid,receipts)
            b=gzip.compress(raw,mtime=0);staged[national]=b;proofs[national]={"selection":"verified_same_run_national","runId":rid,"artifactId":aid,"rawSha256":d,"sha256":sha(b),"currentTariffProved":False}
            for p,sid in owners.items():
                if sid not in ROUTES:continue
                q=by[sid];f,=[f for f in q["files"] if f["path"]==p];raw,proof=get_raw(p,q,f)
                compatible(json_payload(p,(state/"ch"/p).read_bytes()),json_payload(p,raw));staged[p]=raw;proofs[p]=proof
            need(len(staged)==len(ROUTES)+1,"national_projection_complete")
            for name,fn in (("powerup",powerup_inputs),("ecarup",ecarup_inputs)):
                try:
                    inputs,proof=fn(rid,d,aid,by)
                    for path,(raw,rec) in inputs.items():
                        need(path in sel,"chain_path_in_bundle");compatible(json_payload(path,(state/"ch"/path).read_bytes()),json_payload(path,raw))
                    for path,(raw,rec) in inputs.items():staged[path]=raw;proofs[path]=rec
                    chains[name]=proof
                except Exception as e:chains[name]={"status":"blocked_last_good_preserved",**err(e)}
            for p,raw in staged.items():stage_path(state/"ch",p,raw);sel[p]=proofs[p];changed.append(p)
        except Exception as e:blocked.append({"runId":rid,"scope":"national_projection",**err(e)})
    # Swisscharge is a separately sealed source, not a projection of this OICP generation.
    for q in sorted(receipts,key=receipt_order):
        if q["sourceId"]!="CH:swisscharge_full":continue
        for f in q["files"]:
            p=f["path"]
            if p not in sel or owners.get(p)!=q["sourceId"] or not newer(q,sel[p]):continue
            try:
                raw,proof=get_raw(p,q,f);compatible(json_payload(p,(state/"ch"/p).read_bytes()),json_payload(p,raw))
                stage_path(state/"ch",p,raw);sel[p]=proof;changed.append(p)
            except Exception as e:blocked.append({"source":q["sourceId"],"path":p,**err(e)})
    write(path,sel);return {"changed":sorted(set(changed)),"blocked":blocked,"chainResults":chains}
AVIA_FR_SOURCE="FR:avia_picoty_extract"
AVIA_FR_ROLES=("avia_volt_picoty_irve_extract","avia_volt_picoty_station_index")
AVIA_FR_PATHS={r:"data/national/"+r+".json" for r in AVIA_FR_ROLES}
def avia_fr_layout(doc):
    need(doc["operatorFamily"]=="avia","avia_family")
    hits=[c["payload"] for c in doc["components"] if c.get("role")=="prior_distinct_identities"]
    need(len(hits)==1,"avia_envelope")
    parent=hits[0];parts=parent["countryComponents"]["FR"];proof=parent["provenanceByCountry"]["FR"]
    need(parent.get("operator") in ("AVIA","avia","AVIA VOLT / Picoty + AVIA CH"),"avia_identity")
    need(set(parts)==set(AVIA_FR_ROLES) and proof["sourceId"]==AVIA_FR_SOURCE and {f["path"] for f in proof["files"]}==set(AVIA_FR_PATHS.values()),"avia_exact_pair_provenance")
    return parent,parts,proof
def validate_avia_pair(parts):
    a,b=(parts[r] for r in AVIA_FR_ROLES)
    need(a["dataset"]=="avia-volt-picoty-pan-irve-extract" and b["dataset"]=="avia-volt-picoty-station-index" and b["sourceDataset"]==a["dataset"] and a["schemaVersion"]==b["schemaVersion"] and a["generatedAt"]==b["generatedAt"] and a["counts"]==b["counts"],"avia_same_generation")
    scope=a["scope"]
    need(scope["country"]=="FR" and scope["operatorPrefixNormalized"]=="FRPY2" and scope["physicalCpoDirectInventory"] is True and scope["roamingTariffsIncluded"] is False,"avia_fr_identity")
    def index(d):
        m={}
        for s in d["stations"]:
            k=s["stationId"];ids=s["pdcIds"]
            need(k.startswith("FRPY2") and k not in m and len(set(ids))==len(ids) and all(x.startswith("FRPY2") for x in ids),"avia_station_pdc_identity")
            m[k]=set(ids)
        return m
    x,y=index(a),index(b)
    need(x and x==y and len(x)==a["counts"]["stationCount"] and all(s["pdcCount"]==len(s["pdcIds"]) for s in b["stations"]),"avia_index_parity")
    return {"stations":len(x),"pdcReferences":sum(len(v) for v in x.values()),"pdcWithTarificationRaw":a["counts"]["pdcWithTarificationRaw"]}
def apply_avia_pair(doc,q,reader=get_raw):
    parent,old,p=avia_fr_layout(doc)
    need(q["sourceId"]==AVIA_FR_SOURCE and q["technicalValidation"]=="PASS" and q["publication"] is False and q["runtimeAdmission"] is False,"avia_receipt_scope")
    new={};proofs={};files=[]
    # Stage BOTH signed files and compare their shared generation before any mutation.
    for role,path in AVIA_FR_PATHS.items():
        f,=[x for x in q["files"] if x["path"]==path]
        raw,proof=reader(path,q,f)
        need(len(raw)==f["bytes"] and sha(raw)==f["sha256"] and proof["artifactId"]==q["artifactId"] and proof["runId"]==q["runId"] and proof["sha256"]==f["sha256"],"avia_file_receipt")
        v=json_payload(path,raw);compatible(old[role],v)
        new[role]=v;proofs[role]=proof;files.append({"path":path,"bytes":f["bytes"],"sha256":f["sha256"]})
    counts=validate_avia_pair(new)
    prior=copy.deepcopy(p)
    pnew=dict(p,sourceRun=q["runId"],sourceArtifact=q["artifactId"],files=files,renewalReceipt={"runId":q["runId"],"artifactId":q["artifactId"],"jobCompletedAt":q["jobCompletedAt"],"artifactSetSha256":q["artifactSetSha256"],"files":proofs,"sameGeneration":True,"currentTariffProved":False})
    parent["countryComponents"]["FR"]=new;parent["provenanceByCountry"]["FR"]=pnew
    return [{"source":AVIA_FR_SOURCE,"path":AVIA_FR_PATHS[r],"proof":proofs[r],"atomicPair":True} for r in AVIA_FR_ROLES]
def component_bindings(doc,op,source_map):
    # Yield exact paths, owners and mutable payload locations. Never bind by brand alone.
    for c in doc.get("components",[]):
        payload=c.get("payload")
        if not isinstance(payload,dict):continue
        if c.get("sourceId") and c.get("path"):
            yield c,c,"payload",c["sourceId"],c["path"],c
        else:
            p=c.get("provenance",{})
            path=p.get("originalPath")
            sid=p.get("sourceId") or source_map.get((op,path))
            if sid and path:yield c,c,"payload",sid,path,p
        for country,p in payload.get("provenanceByCountry",{}).items():
            if not isinstance(p,dict):continue
            if p.get("sourceId") and p.get("originalPath") and country in payload.get("countryPayloads",{}):
                yield c,payload["countryPayloads"],country,p["sourceId"],p["originalPath"],p
            else:
                for role,v in p.items():
                    if isinstance(v,dict) and v.get("sourceId") and v.get("originalPath") and role in payload.get("countryComponents",{}).get(country,{}):
                        yield c,payload["countryComponents"][country],role,v["sourceId"],v["originalPath"],v
def update_operators(state,receipts):
    ops=read_json(state/"operator-map.json");owners=read_json(state/"owners.json")
    m=read_json(state/"operator-evidence/receipt-bindings.json")["bindings"];multi=collections.defaultdict(set)
    for x in m:
        if x.get("kind") not in ("inventory_only","separate_native_contract") and x.get("sourceId"):multi[(x["family"],x["path"])].add(x["sourceId"])
    source_map={k:next(iter(v)) for k,v in multi.items() if len(v)==1}
    # The existing DOT-NL collector includes the exact official UB2 PAYG overlay.
    # A previous envelope treated it as a legacy-only component; the approved
    # producer and exact path are now verified in the scheduled receipt.
    source_map[("ubitricity","data/operator_direct/ubitricity_nl_payg_exact_overlay.json")]="NL:dotnl"
    changed=[];blocked=[];considered=set()
    for op,file in sorted(ops.items()):
        p=state/"operators"/file;raw=p.read_bytes();doc=json.loads(gzip.decompress(raw))
        before=copy.deepcopy(doc);updates=[]
        if op=="atlante":
            ap=state/"atlante-receipt.json";last=read_json(ap) if ap.exists() else {}
            for q in sorted(receipts,key=receipt_order):
                if q["sourceId"]!="FR:atlante_fr_it" or not newer(q,last):continue
                for f in q["files"]:
                    if f["path"]!="data/national/atlante_direct_fr_it.json.gz":continue
                    try:
                        b,proof=get_raw(f["path"],q,f);v=json_payload(f["path"],b);validate_unified(v)
                        need(sorted(v["countries"])==sorted(doc["countries"]),"atlante_country_scope")
                        if v!=doc:doc=v;updates.append({"source":q["sourceId"],"path":f["path"],"proof":proof})
                        last=proof;write(ap,last)
                    except Exception as e:blocked.append({"operator":op,"source":q["sourceId"],**err(e)})
        else:
            need(doc["operatorFamily"]==op,"operator_identity")
            if op=="avia":
                for q in sorted(receipts,key=receipt_order):
                    if q["sourceId"]!=AVIA_FR_SOURCE:continue
                    try:
                        _,_,proof=avia_fr_layout(doc)
                        old=proof.get("renewalReceipt",{"runId":proof["sourceRun"],"artifactId":proof["sourceArtifact"]})
                        if not newer(q,old):continue
                        hit={f["path"] for f in q["files"]}&set(AVIA_FR_PATHS.values())
                        considered.update((AVIA_FR_SOURCE,p) for p in hit)
                        updates.extend(apply_avia_pair(doc,q))
                    except Exception as e:blocked.append({"operator":op,"source":AVIA_FR_SOURCE,"scope":"atomic_fr_pair",**err(e)})
            for c,parent,key,sid,path,old in list(component_bindings(doc,op,source_map)):
                for q in sorted(receipts,key=receipt_order):
                    if q["sourceId"]!=sid:continue
                    for f in q["files"]:
                        if f["path"]!=path:continue
                        considered.add((sid,path))
                        old_proof=old.get("renewalReceipt",old)
                        prior={"runId":old_proof.get("runId",old_proof.get("sourceRun",0)),"artifactId":old_proof.get("artifactId",old_proof.get("sourceArtifact",0)),"jobCompletedAt":old_proof.get("jobCompletedAt")}
                        if not newer(q,prior):continue
                        try:
                            b,proof=get_raw(path,q,f);v=json_payload(path,b);compatible(parent[key],v)
                            if op=="ubitricity" and sid=="NL:dotnl":
                                need(v.get("dataset")=="nl-ubitricity-direct-payg-exact-overlay" and v.get("country")=="NL" and v.get("partyId")=="UB2" and v.get("policy")==parent[key].get("policy"),"ubitricity_nl_exact_scope")
                                if c.get("role")=="nl_historical_only_legacy_unavailable":
                                    c["role"]="nl_exact_overlay_verified_receipt"
                                    c["qualification"]="verified_scheduled_input_not_fresh_tariff_assertion"
                            parent[key]=v;old["renewalReceipt"]=proof
                            if old is c:
                                old.update(sourceRun=q["runId"],sourceArtifact=q["artifactId"],sourceSha256=proof["sha256"],sourceBytes=proof["bytes"])
                            else:
                                old.update(sourceId=sid,sourceRun=q["runId"],sourceArtifact=q["artifactId"],originalPath=path,originalFileSha256=proof["sha256"],latestGenerationProved=False)
                                if "derivedComponentUpdate" in c:c["derivedComponentUpdate"]["latestRenewalReceipt"]=proof
                            updates.append({"source":sid,"path":path,"proof":proof})
                        except Exception as e:blocked.append({"operator":op,"source":sid,"path":path,**err(e)})
            need(doc["publication"] is False and doc["runtimeAdmission"] is False,"operator_not_admitted")
        if updates:
            b=gzip.compress((json.dumps(doc,ensure_ascii=False,allow_nan=False,sort_keys=True)+"\n").encode(),mtime=0)
            need(json.loads(gzip.decompress(b))==doc,"operator_roundtrip");p.write_bytes(b);changed.append({"operator":op,"updates":updates})
        else:need(doc==before and p.read_bytes()==raw,"unchanged_package")
    return {"changed":changed,"blocked":blocked,"matchedBindings":len(considered),"allFamilies":len(ops)}
def derive(root,receipts,meta):
    state=root/"state";verify_state(root)
    results={"FR:canonical":update_fr(state,receipts),"CH:swiss_bundle":update_ch(state,receipts),"operators":update_operators(state,receipts)}
    # Full immutable state is retained; candidate outputs always regenerated with
    # their explicit selected input hashes and validators, never published.
    output=root/"candidates";output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        p=Path(t);f=read_json(state/"fr-selection.json");c=read_json(state/"ch-selection.json")
        fc.run_bound(p/"fr",state/"fr",{k:v["sha256"] for k,v in f.items()})
        fc.validate_output(p/"fr")
        ci=p/"ch-inputs";shutil.copytree(state/"ch",ci)
        write(ci/"input-manifest.json",{"schemaVersion":1,"source":"CH:swiss_bundle_inputs","branch":"rebuild/v9-20261020","origin":"explicit_signed_mixed_generation_candidate_no_admission","files":{k:v["sha256"] for k,v in c.items()}})
        sb.run(p/"ch",ci);sb.validate_output(p/"ch");si.run(p/"integration",p/"ch");si.validate_output(p/"integration")
        results["FR:canonical"]["candidate"]=emit_candidate(output,"france-canonical",p/"fr"/fc.OUTPUT)
        results["CH:swiss_bundle"]["candidate"]=emit_candidate(output,"swiss-bundle",p/"ch"/sb.BUNDLE)
        results["CH:swiss_integration"]={"candidate":emit_candidate(output,"swiss-integration",p/"integration"/si.OUTPUT),"bundleSha256":results["CH:swiss_bundle"]["candidate"]["uncompressedSha256"]}
    state_manifest(root,meta);verify_state(root)
    write(root/"result.json",{"results":results,"publication":False,"runtimeAdmission":False,"supplierCalls":0,"stateValid":True,"strictFreshGeneration":False})
    return results
def pin_for(a,jobid=None):
    o=a["workflow_run"];p={"runId":o["id"],"headSha":o["head_sha"],"artifactId":a["id"],"sha256":a["digest"].split(":",1)[1],"bytes":a["size_in_bytes"]}
    if jobid:p["jobId"]=jobid
    return p
def listed(name,page):
    return gh(f"actions/artifacts?name={name}&per_page=100&page={page}")["artifacts"]
def prior_state(current,seed,out):
    # Only the most recent successful same-workflow state is restored; expired
    # last-good is a blocker, not permission to silently revert.
    for a in listed(STATE_ART,1):
        if a["name"]!=STATE_ART:continue
        o=a["workflow_run"]
        if o["head_branch"]!="main" or o["id"]==current["id"]:continue
        r=gh("actions/runs/"+str(o["id"]));need(r["workflow_id"]==current["workflow_id"] and r["event"]=="schedule","state_workflow")
        jobs=all_items(gh,f"actions/runs/{o['id']}/jobs?per_page=100","jobs");match=[j for j in jobs if j["name"]==JOB]
        if len(match)!=1 or match[0]["conclusion"]!="success":continue
        need(match[0]["run_id"]==o["id"] and match[0]["head_sha"]==o["head_sha"],"state_job_origin")
        need(not a["expired"],"last_verified_state_expired")
        with open_pin(pin_for(a)) as z:return unpack_state(z,out)
    with open_pin(seed) as z:return unpack_state(z,out)
def receipt_history(current,meta):
    cutoff=meta["scanSince"];receipts={};seen=set();stop=False
    for page in range(1,11):
        entries=listed(PREP_ART,page)
        for a in entries:
            if a["created_at"]<cutoff:stop=True;break
            if a["id"] in seen:continue
            seen.add(a["id"]);o=a["workflow_run"]
            if o["head_branch"]!="main":continue
            r=gh("actions/runs/"+str(o["id"]));need(r["workflow_id"]==current["workflow_id"] and r["event"]=="schedule","receipt_workflow")
            jobs=all_items(gh,f"actions/runs/{o['id']}/jobs?per_page=100","jobs")
            hit=[j for j in jobs if j["name"]=="prepare-import-inputs" and j["conclusion"]=="success"]
            if len(hit)!=1:continue
            need(hit[0]["run_id"]==o["id"] and hit[0]["head_sha"]==o["head_sha"],"receipt_job_origin")
            need(not a["expired"],"prepared_receipt_expired")
            with open_pin(pin_for(a)) as z:
                res=json.loads(z.read("result.json"));need(res["runId"]==o["id"] and res["sourceHead"]==o["head_sha"] and res["publication"] is False and res["runtimeAdmission"] is False,"receipt_origin")
                for sid,v in res["rows"].items():
                    if v["status"]!="verified_import_input":continue
                    q=v["receipt"];need(q==json.loads(z.read("receipts/"+sid.replace(":","_")+".json")) and q["runId"]==o["id"] and q["technicalValidation"]=="PASS","receipt_integrity")
                    receipts[(sid,q["artifactId"])]=q
        if stop or len(entries)<100:break
    else:raise ValueError("receipt_history_limit")
    return list(receipts.values())
def candidate_workflow(body,head,seed):
    old=yaml.load(body,Loader=yaml.BaseLoader);need(JOB not in old["jobs"] and "prepare-import-inputs" in old["jobs"],"base_schedule")
    lines=["","  "+JOB+":","    needs: prepare-import-inputs","    if: always() && !cancelled() && needs.prepare-import-inputs.result == 'success' && github.repository == 'yass3705/tesla-charge-companion-data-lab' && github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.run_attempt == 1","    concurrency:","      group: v9-derived-candidate-state","      cancel-in-progress: false","    runs-on: ubuntu-24.04","    timeout-minutes: 90","    permissions:","      contents: read","      actions: read","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1","      - name: Derive verified aggregate and operator candidates","        env:","          GH_TOKEN: "+'$'+"{{ github.token }}","          STATE_SEED: '"+json.dumps(seed,separators=(",",":"))+"'","        run: python scripts/v9_g2_recurring_derived.py --out \"$RUNNER_TEMP/derived\"","      - name: Verify safe output","        run: python scripts/public_safety_check.py \"$RUNNER_TEMP/derived\"","      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: "+STATE_ART,"          path: "+'$'+"{{ runner.temp }}/derived","          if-no-files-found: error","          retention-days: 30"]
    candidate=body.rstrip()+"\n"+"\n".join(lines)+"\n";new=yaml.load(candidate,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in new.items() if k!="jobs"} and set(new["jobs"])==set(old["jobs"])|{JOB} and all(new["jobs"][k]==v for k,v in old["jobs"].items()),"no_existing_job_or_cron_change")
    return candidate
def audit(out,plan,git):
    seed=out/"bootstrap";seed.mkdir();receipts=bootstrap(seed,plan);m=verify_state(seed)
    q=list(receipts.values())
    result=derive(seed,q,dict(m["meta"],appliedReceipts=sorted(q["artifactId"] for q in q)))
    # Replay the exact same receipts: no source rollback, no extra component update.
    before=digest_paths(seed/"state")
    r=update_fr(seed/"state",q);c=update_ch(seed/"state",q);o=update_operators(seed/"state",q)
    need(not r["changed"] and not c["changed"] and not o["changed"] and digest_paths(seed/"state")==before,"idempotent_receipt_replay")
    verify_state(seed)
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/"copy";shutil.copytree(seed,p);f=next(x for x in (p/"state/fr").rglob("*") if x.is_file());f.write_bytes(f.read_bytes()+b"\n")
        try:verify_state(p)
        except ValueError:pass
        else:raise ValueError("tampered_state_accepted")
    # The bootstrap state is part of this audit artifact. The exact artifact id
    # is filled in only after external verification; no installation in the audit.
    body=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml")
    head=git("rev-parse","HEAD").strip()
    candidate=candidate_workflow(body,head,{"runId":0,"headSha":head,"artifactId":0,"sha256":"pending","bytes":0})
    (out/"v9-scheduled-derived-reviewed.template.yml").write_text(candidate)
    write(out/"summary.json",{"status":"candidate_pass","actualInputs":len(q),"families":17,"threeAggregateCandidates":True,"statePaths":len(verify_state(seed)["files"]),"idempotentReplay":True,"tamperedStateRejected":True,"workflowTemplateSha256":sha(candidate.encode()),"newCronExpressions":0,"firstActualSchedulePending":True,"supplierCalls":0,"publication":False,"runtimeAdmission":False})
def audit_delta(out,plan,git):
    """Reuse the previous qualification state if it passed; test the runtime restore
    path and previously verified PowerUp chain. No new supplier requests."""
    import io,zipfile
    a=plan["derivedRenewalRepair"];r=gh("actions/runs/"+str(a["priorRunId"]))
    need(r["head_sha"]==a["priorHeadSha"] and r["status"]=="completed","prior_audit_identity")
    seed=out/"bootstrap"
    if r["conclusion"]=="success":
        jobs=all_items(gh,f"actions/runs/{r['id']}/jobs?per_page=100","jobs");j,=[j for j in jobs if j["name"]=="audit"]
        need(j["conclusion"]=="success" and j["head_sha"]==r["head_sha"],"prior_audit_success")
        arts=all_items(gh,f"actions/runs/{r['id']}/artifacts?per_page=100","artifacts");x,=[x for x in arts if x["name"]=="tcc-v9-global-electroverse-cycle"]
        with open_pin(pin_for(x)) as z:
            prev=json.loads(z.read("summary.json"));need(prev["status"]=="candidate_pass" and prev["idempotentReplay"] and prev["tamperedStateRejected"],"prior_candidate_proof")
            m=unpack_state(z,seed)
    else:
        seed.mkdir();bootstrap(seed,plan);m=verify_state(seed)
    q=[]
    for p in plan["chatFinalization"]["prepared"]:
        rr,_=prepared(p);q.extend(rr.values())
    result=derive(seed,q,dict(m["meta"],appliedReceipts=sorted(q["artifactId"] for q in q)))
    before=digest_paths(seed/"state")
    fr=update_fr(seed/"state",q);ch=update_ch(seed/"state",q);op=update_operators(seed/"state",q)
    need(not fr["changed"] and not ch["changed"] and not op["changed"] and before==digest_paths(seed/"state"),"idempotent_delta")
    # Test the exact ZIP restore contract, both bootstrap-prefixed and live state.
    for prefix in ("","bootstrap/"):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for path in sorted((seed/"state").rglob("*")):
                if path.is_file():z.write(path,prefix+path.relative_to(seed).as_posix())
            z.write(seed/"state-manifest.json",prefix+"state-manifest.json")
        with zipfile.ZipFile(b) as z,tempfile.TemporaryDirectory() as t:
            p=Path(t)/"restore";unpack_state(z,p);need(digest_paths(p/"state")==before,"state_zip_roundtrip")
            f=next(x for x in (p/"state/fr").rglob("*") if x.is_file());f.write_bytes(f.read_bytes()+b"\n")
            try:verify_state(p)
            except ValueError:pass
            else:raise ValueError("tampered_restored_state_accepted")
    # Reuse the two full signed PowerUp receipts already reviewed, not a new
    # national acquisition; this exercises exact terminal ownership in real data.
    proof=json.loads((ROOT/"docs/v9-rebuild/evidence/renewal-20261128/g2-swiss-input-paths-46725337992.json").read_bytes())
    pw=proof["powerUp"];by={v["sourceId"]:v for v in (pw["parentReceipt"],pw["terminalReceipt"])}
    paths,p=powerup_inputs(proof["sourceRunId"],proof["national"]["rawNationalSha256"],proof["national"]["artifactId"],by)
    need(p["status"]=="same_generation_terminal_verified" and len(paths)==1,"actual_powerup_terminal")
    need(powerup_inputs(proof["sourceRunId"],proof["national"]["rawNationalSha256"],proof["national"]["artifactId"],{})[1]["status"]=="deferred_missing_complete_chain","missing_chain_fail_closed")
    # eCarUp has no fresh complete scheduled Wednesday generation yet; keep explicit.
    need(ecarup_inputs(proof["sourceRunId"],proof["national"]["rawNationalSha256"],proof["national"]["artifactId"],{})[1]["status"]=="deferred_missing_complete_chain","missing_ecarup_fail_closed")
    body=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml");head=git("rev-parse","HEAD").strip()
    candidate=candidate_workflow(body,head,{"runId":0,"headSha":head,"artifactId":0,"sha256":"pending","bytes":0})
    (out/"v9-scheduled-derived-reviewed.template.yml").write_text(candidate)
    write(out/"summary.json",{"status":"candidate_pass","priorQualificationRun":r["id"],"priorConclusion":r["conclusion"],"actualPreparedInputs":len(q),"families":17,"threeAggregateCandidates":True,"statePaths":len(verify_state(seed)["files"]),"idempotentReplay":True,"tamperedStateRejected":True,"stateArchiveRoundtrip":True,"actualPowerUpTerminalProof":p,"ecarupFirstLiveProofPending":True,"workflowTemplateSha256":sha(candidate.encode()),"newCronExpressions":0,"firstActualSchedulePending":True,"supplierCalls":0,"publication":False,"runtimeAdmission":False})

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    need(not a.out.exists() and not a.out.resolve().is_relative_to(ROOT),"isolated_output")
    rid=int(os.environ["GITHUB_RUN_ID"]);r=gh("actions/runs/"+str(rid));need(eligible_run(r) and r["head_sha"]==os.environ["GITHUB_SHA"],"current_schedule")
    seed=json.loads(os.environ["STATE_SEED"]);m=prior_state(r,seed,a.out)
    q=receipt_history(r,m["meta"])
    # Preserve a short overlap to catch delayed jobs. Per-path receipt order and
    # idempotency prevent replay from replacing newer data.
    from datetime import datetime,timedelta,timezone
    cutoff=(datetime.now(timezone.utc)-timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta=dict(m["meta"],runId=rid,scanSince=cutoff,appliedReceipts=sorted({x["artifactId"] for x in q}))
    derive(a.out,q,meta)
if __name__=="__main__":main()
