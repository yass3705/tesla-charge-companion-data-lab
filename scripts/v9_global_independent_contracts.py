#!/usr/bin/env python3
"""Actual independent residual executions; no provider acquisition."""
import json,os,subprocess,sys
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts"),str(ROOT/"tests")]
from scripts.v9_global_closure import sha
from scripts.v9_g2_final_six_batch import need
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_global_parent_chains import err
from scripts.v9_global_recurring_chains import national
from scripts.v9_fixed_core_scheduled import bootstrap
from scripts.v9_verified_renewal_inputs import seal,fixed_continuation,verified_state
from scripts.v9_swiss_shared_projection import project
from scripts.swiss_national_input import operator_records
from v9_rebuild.orchestrator import read_sources,artifact_digest,run_batch
from v9_rebuild import france_fixed_watch,swiss_move,cwd_script
from tests import test_v9_france_fixed_watch as watch_fixture
S={s["id"]:s for s in read_sources()}
WATCH="FR:fixed_tariff_watch"
MOBIVE="FR:mobive"
MOVE=("CH:cci_move","CH:soc_move","CH:mmn_move")
PROJECTIONS=("CH:ionity_national","CH:lidl_official","CH:plenitude_official")
def receipt(sid):
    return json.loads((ROOT/S[sid]["evidence"]).read_bytes())
def norm(doc):
    return {k:v for k,v in doc.items() if k not in ("refresh","generatedAt","updatedAt","retrievedAt")}
def watch(root):
    root.mkdir();spec=S[WATCH]
    b=bootstrap(root/"signed",spec,france_fixed_watch)
    fixtures=root/"fixtures";fixtures.mkdir()
    seeds=watch_fixture.seed_files(fixtures)
    initial=root/"initial";initial.mkdir();stage=initial/"staged"
    france_fixed_watch.run(stage,seeds=seeds,runner=watch_fixture.runner)
    seal(initial,spec,stage,parent_sha=None)
    a,r=fixed_continuation(root/"first",spec,france_fixed_watch,initial,watch_fixture.runner)
    c,q=fixed_continuation(root/"second",spec,france_fixed_watch,root/"first",watch_fixture.runner)
    need(all(x["status"]=="unchanged" for x in r["results"]+q["results"]),"watch_continuation")
    state=verified_state(root/"second",spec)
    for p in france_fixed_watch.DATA:
        need(norm(json.loads((state/p).read_bytes()))==norm(json.loads(seeds[p].read_bytes())),"watch_terms_unchanged")
    # Changed source context or price must fail closed, not replace the baseline.
    with patch.dict(watch_fixture.PAGES,{"dream-energy.fr":"recharge coûte 0,98 €/kWh"}):
        try:fixed_continuation(root/"changed",spec,france_fixed_watch,root/"second",watch_fixture.runner)
        except (ValueError,RuntimeError):pass
        else:raise ValueError("watch_price_change_accepted")
    need(not (root/"changed/manifest.json").exists(),"watch_partial_admitted")
    return {"status":"fixed_watch_continuation_fixture_pass","signedInitial":b,"firstSetSha256":a["artifact_set_sha256"],"secondSetSha256":c["artifact_set_sha256"],"changedPriceRejected":True,"historySelectionAndOverlapPending":True,"freshAcquisition":False}
def mobive(root,watch_root):
    root.mkdir()
    r=restore_receipt(S[MOBIVE]["evidence"],root)
    watch_state=verified_state(watch_root/"signed",S[WATCH])
    a=json.loads((root/"mobive_official_france.json").read_bytes())
    b=json.loads((watch_state/"data/operator_direct/mobive_official_france.json").read_bytes())
    equal=norm(a)==norm(b)
    return {"status":"mobive_payload_parity_pass" if equal else "mobive_overlap_distinct_payload","sourceArtifactId":r["artifactId"],"fixedWatchArtifactId":receipt(WATCH)["artifactId"],"sameTariffPayload":equal,"sourceKeys":sorted(a),"watchKeys":sorted(b),"separateAcquisitionProhibitedUntilScopeReview":True,"freshAcquisition":False}
def move(root,pin,digest,runner):
    root.mkdir();rows={}
    for sid in MOVE:
        try:
            r=receipt(sid);fs={x["path"]:x["sha256"] for x in r["files"]}
            method=S[sid]["method"];script=Path("scripts")/swiss_move.METHODS[method][0]
            paths=(*swiss_move.INPUTS,script,Path("scripts/swiss_national_input.py"))
            need(all(sha((ROOT/p).read_bytes())==fs[str(p)] for p in paths),"move_archived_input_changed")
            archived=root/(sid.replace(":","_")+"-signed");archived.mkdir()
            restore_receipt(S[sid]["evidence"],archived)
            prior=swiss_move.validate_output(archived,method)
            folder=root/sid.replace(":","_")
            with patch.dict(os.environ,TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=digest):
                m=run_batch([S[sid]],folder,workers=1,attempts=1,runner=runner)
                row=m["sources"][0];need(row["status"]=="ok","move_collector")
                state=verified_state(folder,S[sid]);output=swiss_move.validate_output(state,method)
            owner=swiss_move.METHODS[method][3]
            groups=json.loads(pin.read_bytes())["EVSEData"]
            records,ambiguous=operator_records(groups,owner)
            ids={x["evseId"] for x in output["evses"]+output["unresolved"]}
            need(not ambiguous and ids==set(records),"move_national_exact_scope")
            need(sha(pin.read_bytes())==digest,"national_modified")
            rows[sid]={"status":"move_pinned_projection_pass","nationalSha256":digest,"artifactSetSha256":row["artifact_set_sha256"],"archivedEvidence":{str(p):fs[str(p)] for p in paths},"oldEvseCount":prior["nationalEvseCount"],"currentEvseCount":len(ids),"freshTariffProof":False,"scope":"national_projection_only","recurringParentIntegrationPending":True}
        except Exception as e:rows[sid]={"status":"move_projection_blocked",**err(e)}
    return rows
def run(root):
    rows={}
    def one(sid,fn):
        try:rows[sid]=fn()
        except Exception as e:rows[sid]={"status":"independent_contract_blocked",**err(e)}
    one(WATCH,lambda:watch(root/"watch"))
    one(MOBIVE,lambda:mobive(root/"mobive",root/"watch"))
    try:
        n=root/"national";n.mkdir();pin,m=national(n);d=m["sha256"]
        guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        def runner(command,**kwargs):
            env=dict(kwargs.pop("env",None) or os.environ)
            env["PYTHONPATH"]=str(guard)+os.pathsep+env.get("PYTHONPATH","")
            env["PYTHONDONTWRITEBYTECODE"]="1";env.pop("GH_TOKEN",None);env.pop("GITHUB_TOKEN",None)
            return subprocess.run(command,env=env,**kwargs)
        probe=runner([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],capture_output=True,text=True,timeout=10)
        need(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
        rows.update(move(root/"move",pin,d,runner))
        # Actual isolated national projection only; consolidation is still a CLI gate.
        r=project(root/"swiss-projections",pin,d,list(PROJECTIONS))
        for sid,p in r["rows"].items():
            rows[sid]={"status":"swiss_pinned_projection_pass" if p["status"]=="ok" else "swiss_pinned_projection_blocked","execution":p,"nationalSha256":d,"freshTariffProof":False,"multicountryRuntimeParityPending":True,"recurringParentIntegrationPending":True}
    except Exception as e:
        for sid in (*MOVE,*PROJECTIONS):rows.setdefault(sid,{"status":"national_parent_blocked",**err(e)})
    return rows

def retry(root):
    # Reuse signed public evidence, not checkout versions of archived tariff data.
    from collections import Counter,defaultdict
    from v9_rebuild.orchestrator import run_isolated_process
    rows={}
    def one(sid,fn):
        try:rows[sid]=fn()
        except Exception as e:rows[sid]={"status":"independent_contract_blocked",**err(e)}
    def mobive_exact():
        a=root/"mobive";a.mkdir();r=restore_receipt(S[MOBIVE]["evidence"],a)
        b=root/"watch-signed";r2=bootstrap(b,S[WATCH],france_fixed_watch)
        source=json.loads((a/"mobive_official_france.json").read_bytes())
        watched=json.loads((verified_state(b,S[WATCH])/"data/operator_direct/mobive_official_france.json").read_bytes())
        sa=source["sourceEvidence"];sb=watched["sourceEvidence"]
        def contract(x):
            return {k:v for k,v in x.items() if k not in ("refresh","generatedAt","updatedAt","retrievedAt","sourceEvidence")}
        same=contract(source)==contract(watched)
        fingerprint=sa["relevantTariffFingerprintSha256"]==sb["relevantTariffFingerprintSha256"]
        official=sa["officialOnly"] is True and sb["officialOnly"] is True
        def links(s):return sorted((x["key"],x["url"],x["httpStatus"]) for x in s["sources"])
        need(same and fingerprint and official and links(sa)==links(sb),"mobive_tariff_or_scope_difference")
        return {"status":"mobive_tariff_scope_parity_pass","sourceArtifactId":r["artifactId"],"fixedWatchArtifactId":r2["artifactId"],"sameTariffAndScope":True,"sameRelevantTariffFingerprint":True,"sameOfficialSources":True,"rawEvidencePreservedSeparately":True,"recommendation":"one recurring price source; retain official watch provenance and avoid redundant requests","scheduleSelectionPending":True,"freshAcquisition":False}
    one(MOBIVE,mobive_exact)
    try:
        n=root/"national";n.mkdir();pin,m=national(n);d=m["sha256"]
        groups=json.loads(pin.read_bytes())["EVSEData"]
        guard=root/"guard";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        def runner(command,**kwargs):
            env=dict(kwargs.pop("env",None) or os.environ)
            env["PYTHONPATH"]=str(guard)+os.pathsep+env.get("PYTHONPATH","")
            env["PYTHONDONTWRITEBYTECODE"]="1";env.pop("GH_TOKEN",None);env.pop("GITHUB_TOKEN",None)
            return run_isolated_process(command,env=env,**kwargs)
        probe=runner([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],capture_output=True,text=True,timeout=10)
        need(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
        def one_move(sid):
            method=S[sid]["method"];r=receipt(sid);fs={x["path"]:x["sha256"] for x in r["files"]}
            old=root/(sid.replace(":","_")+"-signed");old.mkdir()
            restore_receipt(S[sid]["evidence"],old)
            prior=swiss_move.validate_output(old,method)
            script=Path("scripts")/swiss_move.METHODS[method][0]
            paths=(*swiss_move.INPUTS,script,Path("scripts/swiss_national_input.py"))
            differences=[{"path":str(p),"signedSha256":fs[str(p)],"checkoutSha256":sha((ROOT/p).read_bytes())} for p in paths if sha((ROOT/p).read_bytes())!=fs[str(p)]]
            b=root/sid.replace(":","_");b.mkdir();stage=b/"staged"
            with patch.dict(os.environ,TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=d):
                swiss_move.run(stage,method,runner=runner,input_root=old)
                result=swiss_move.validate_output(stage,method)
            need(all(sha((stage/p).read_bytes())==fs[str(p)] for p in swiss_move.INPUTS),"move_signed_inputs_changed")
            prefix=swiss_move.METHODS[method][3]+"*";identities=defaultdict(list)
            for g in groups:
                for rec in g["EVSEDataRecord"]:
                    k=rec.get("EvseID","")
                    if isinstance(k,str) and k.startswith(prefix):identities[k].append(g["OperatorID"])
            duplicates={k for k,v in identities.items() if len(v)>1}
            ids={x["evseId"] for x in result["evses"]+result["unresolved"]}
            excluded={x["evseId"] for x in result["unresolved"] if x.get("reason")=="ambiguous_national_identity"}
            need(ids==set(identities) and excluded==duplicates and not (duplicates & {x["evseId"] for x in result["evses"]}),"move_exact_prefix_and_ambiguity")
            need(sha(pin.read_bytes())==d,"national_modified")
            row=seal(b,S[sid],stage,parent_sha=d)
            return {"status":"move_pinned_projection_pass","nationalSha256":d,"artifactSetSha256":row["artifact_set_sha256"],"signedInputArtifactId":r["artifactId"],"signedTariffFiles":{str(p):fs[str(p)] for p in swiss_move.INPUTS},"checkoutDifferences":differences,"oldEvseCount":prior["nationalEvseCount"],"currentEvseCount":len(ids),"ambiguousNationalIdentities":len(duplicates),"nationalOwnerCounts":dict(Counter(o for v in identities.values() for o in v)),"pricedEvseCount":len(result["evses"]),"freshTariffProof":False,"scope":"national_projection_only","recurringParentIntegrationPending":True}
        for sid in MOVE:one(sid,lambda sid=sid:one_move(sid))
        r=project(root/"swiss-projections",pin,d,["CH:ionity_national","CH:lidl_official"])
        for sid,p in r["rows"].items():
            rows[sid]={"status":"swiss_pinned_projection_pass" if p["status"]=="ok" else "swiss_pinned_projection_blocked","execution":p,"nationalSha256":d,"freshTariffProof":False,"multicountryRuntimeParityPending":True,"recurringParentIntegrationPending":True}
    except Exception as e:
        for sid in (*MOVE,"CH:ionity_national","CH:lidl_official"):rows.setdefault(sid,{"status":"national_parent_blocked",**err(e)})
    return rows
