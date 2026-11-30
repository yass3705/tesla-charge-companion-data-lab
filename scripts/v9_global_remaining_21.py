#!/usr/bin/env python3
"""Global resolution on 106-route baseline; retain explicit per-source outcomes."""
import collections,gzip,json,re,shutil,tempfile
from pathlib import Path
import yaml
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_global_next_residual import signed
from scripts.v9_global_recurring_chains import national
from scripts.v9_ecarup_live_chain import RAW
from scripts.v9_ecarup_scheduled import ROUTES
from scripts.v9_ebs_scheduled_extension import advance
from scripts.v9_verified_renewal_inputs import seal,verified_state
from scripts.v9_uk_verified_price_scope import project
from scripts.v9_residual_renewals import S
from scripts.v9_global_final_residual import GATES
from v9_rebuild import izivia_fast,france_irve
from v9_rebuild.orchestrator import artifact_digest
def reject(fn):
    try:fn()
    except (ValueError,OSError,RuntimeError,KeyError):return
    raise ValueError("invalid_state_accepted")
def ebs(root):
    root.mkdir();parent=root/"parent";parent.mkdir();n=parent/"national";n.mkdir()
    pin,m=national(n);d=m["sha256"]
    source=root/"signed";r=signed("CH:ecarup_owner",source)
    rawsha=sha((source/RAW).read_bytes())
    folder=parent/"result/collections/CH_ecarup_owner";folder.mkdir(parents=True)
    stage=folder/"staged";shutil.copytree(source,stage)
    s=seal(folder,S["CH:ecarup_owner"],stage,parent_sha=None)
    write(parent/"proof.json",{"status":"complete","publication":False,"nationalSha256":d,"rawSha256":rawsha,"rows":{"CH:ecarup_owner":{"artifactSetSha256":s["artifact_set_sha256"]}}})
    q=advance(parent,root/"ebs")
    need(q["counts"]=={"nationalEvseCount":6,"pricedEvseCount":3,"unresolvedEvseCount":3},"ebs_fixture_parity")
    verified_state(root/"ebs/collection",S["CH:ebs_ecarup"])
    original=pin.read_bytes()
    try:
        pin.write_bytes(original+b" ");reject(lambda:advance(parent,root/"bad"))
    finally:pin.write_bytes(original)
    need(not (root/"bad/collection/manifest.json").exists(),"ebs_tamper_admitted")
    return dict(q,status="ebs_recurring_candidate_pass",historicalFixtureOnly=True,liveSchedulePending=True,tamperedParentRejected=True)
def candidate(out,base,head):
    old=yaml.load(base,Loader=yaml.BaseLoader)
    start=base.index("  ecarup-shared-renewal:\n")
    section=base[start:]
    need(not re.search(r"(?m)^  [a-z][a-z-]+:$",section.split("\n",1)[1]),"ecarup_job_boundary")
    section=re.sub(r"(?m)^          ref: [a-f0-9]{40}$","          ref: "+head,section,count=1)
    def expr(t):return "$"+"{{ "+t+" }}"
    lines=["      - name: Derive EBS from the verified eCarUp generation","        id: ebs","        if: steps.safe.outcome == 'success'","        continue-on-error: true","        run: |",'          python scripts/v9_ebs_scheduled_extension.py --parent "$RUNNER_TEMP/ecarup" --out "$RUNNER_TEMP/ebs"','          python scripts/public_safety_check.py "$RUNNER_TEMP/ebs"',"      - name: Retain verified EBS collection","        if: steps.ebs.outcome == 'success'","        continue-on-error: true","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-collection-CH_ebs_ecarup","          path: |","            "+expr("runner.temp")+"/ebs/collection/manifest.json","            "+expr("runner.temp")+"/ebs/collection/objects","          if-no-files-found: error","          retention-days: 30","      - name: Retain EBS provenance","        if: steps.ebs.outcome == 'success'","        continue-on-error: true","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-ebs-generation-proof","          path: "+expr("runner.temp")+"/ebs/proof.json","          if-no-files-found: error","          retention-days: 30"]
    new=base[:start]+section.rstrip()+"\n"+"\n".join(lines)+"\n"
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"} and all(after["jobs"][k]==v for k,v in old["jobs"].items() if k!="ecarup-shared-renewal"),"existing_schedule_modified")
    o=old["jobs"]["ecarup-shared-renewal"];n=after["jobs"]["ecarup-shared-renewal"]
    need({k:v for k,v in o.items() if k!="steps"}=={k:v for k,v in n.items() if k!="steps"} and o["steps"][1:]==n["steps"][1:len(o["steps"])],"existing_ecarup_steps_modified")
    p=out/"v9-scheduled-ebs-reviewed.yml";p.write_text(new)
    return {"status":"PASS","sources":["CH:ebs_ecarup"],"candidateSha256":sha(p.read_bytes()),"checkout":head,"newCronExpressions":0,"installed":False}
def uk(root,watch):
    root.mkdir()
    t=watch["manualTariffs"];p=watch["pages"]["https://pogocharge.com/pricing/"]
    need(p["status"]=="retrieved_review_required","pogo_page_unavailable")
    confirmed=[]
    for mode,price in (("AC","0.56"),("DC","0.65")):
        sid="POGO-DIRECT-"+mode
        need(t[sid]["expectedComponents"]==[{"type":"ENERGY","price":float(price)}],"pogo_expected_price")
        if any(f"{mode} Tariff £{price} per kWh" in x for x in p["priceContext"]):confirmed.append(sid)
    need(len(confirmed)==2,"pogo_exact_context")
    state=root/"signed";r=signed("UK:validated_open_feeds",state)
    q=project(state,root/"projected",confirmed=confirmed)
    q.update(status="native_and_pogo_candidate_pass",signedArtifact=r["artifactId"],officialPageTextSha256=p["textSha256"],officialPagesRetrieved=watch["retrievedPages"],officialPagesTotal=watch["pageCount"],cliAdmissionPending=True,remainingManualIds=sorted(set(t)-set(confirmed)))
    return q
def izivia(root):
    root.mkdir();irve=root/"irve";iz=root/"izivia"
    a=signed("FR:irve_national",irve);b=signed("FR:izivia_fast",iz)
    france_irve.validate_output(irve);izivia_fast.validate_output(iz)
    old=json.loads(gzip.decompress((iz/izivia_fast.NATIONAL).read_bytes()))
    allrows=json.loads(gzip.decompress((irve/france_irve.STATIC/"all.json.gz").read_bytes()))
    norm=lambda s:re.sub(r"[^A-Z0-9]","",str(s).upper())
    oldfast={norm(s["stationId"]):s for s in old["stations"] if s.get("network")=="IZIVIA FAST"}
    candidates=collections.defaultdict(list)
    for r in allrows:
        code=norm(r[0])
        if re.fullmatch(r"FRIZFPFAST\d+",code):candidates[code].append(r)
    oldops=collections.Counter(r[5] for k,rs in candidates.items() if k in oldfast for r in rs)
    exact=[];rejected={}
    for k,rows in sorted(candidates.items()):
        if len(rows)!=1:rejected[k]="ambiguous_station_id";continue
        row=rows[0]
        if k not in oldfast:rejected[k]="new_station_needs_network_identity";continue
        p=oldfast[k];evses={norm(e) for g in row[8] for e in g[6]}
        oldev={norm(e) for e in p["pdcIds"]}
        if not evses&oldev:rejected[k]="no_shared_evse_identity";continue
        exact.append({"stationId":k,"irveStationId":row[0],"operator":row[5],"currentEvseCount":len(evses),"sharedEvseCount":len(evses&oldev)})
    return {"status":"current_irve_pan_identity_crosswalk","irveArtifactId":a["artifactId"],"panReferenceArtifactId":b["artifactId"],"historicalFastStations":len(oldfast),"currentFastIdCandidates":len(candidates),"exactStationAndEvse":len(exact),"missingHistoricalIds":sorted(set(oldfast)-set(candidates)),"rejected":rejected,"operators":dict(oldops),"exactBindings":exact,"freshPanReplacementNotAdmitted":True}
def audit(out,plan,git):
    a=plan["all21Resolution"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==106 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==29,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(active)==21 and active==set(a["sources"]),"all21_scope")
    u=a["ukWatch"]
    with archive(a["runId"],a["headSha"],u["artifactId"],u["sha256"],u["bytes"]) as z:
        watch=json.loads(z.read("proof.json"))
        need(watch["pageCount"]==12 and len(watch["manualTariffs"])==12 and watch["publication"] is False,"uk_watch_proof")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);proofs={}
        for sid,fn in [("CH:ebs_ecarup",lambda:ebs(root/"ebs")),("UK:validated_open_feeds",lambda:uk(root/"uk",watch)),("FR:izivia_fast",lambda:izivia(root/"izivia"))]:
            try:proofs[sid]=fn()
            except Exception as e:proofs[sid]={"status":"blocked",**err(e)}
        try:ca=candidate(out,git("show",plan["base"]+":.github/workflows/v9-scheduled.yml"),git("rev-parse","HEAD").strip()) if proofs["CH:ebs_ecarup"]["status"]=="ebs_recurring_candidate_pass" else {"status":"blocked","sources":[]}
        except Exception as e:ca={"status":"candidate_blocked",**err(e)}
        write(out/"ebs-schedule-candidate.json",ca)
    jobs={"CH:ail_emoti":"live-swiss-official","CH:ebs_closeout":"live-swiss-official","CH:plenitude_closeout":"live-swiss-official","CH:iwb_basel":"live-atlas + live-swiss-official","CH:cpi_finalization":"live-atlas","CH:cci_move":"live-atlas","CH:mmn_move":"live-atlas","CH:soc_move":"live-atlas","CH:easy_closeouts":"live-atlas (SOC input)","FR:waat_monta_public":"live-waat"}
    for sid in active:
        r=rows[sid];prior=r.get("allRemainingQualification",{}).get("specific",{})
        if sid in proofs:q=proofs[sid]
        elif sid in jobs:q={"status":"supplier_proof_job","job":jobs[sid],"gate":GATES[sid]}
        elif sid in ("CH:swiss_bundle","FR:canonical","FR:treated_reliability"):
            binding=prior["bindingCoverage"]
            q={"status":"aggregate_dependency_ledger","requiredPaths":binding["required"],"configuredCandidates":binding["withConfiguredCandidate"],"missingConfigured":binding["missingConfigured"],"gate":GATES[sid],"currentArtifactBindingsStillRequired":True}
        elif sid=="CH:swiss_integration":q={"status":"blocked_by_parent_bundle","gate":GATES[sid],"parent":"CH:swiss_bundle"}
        elif sid=="FR:atlante_fr_it":q={"status":"cli_runtime_parity_pending","artifactId":15413209033,"gate":GATES[sid]}
        elif sid in ("BE:final_gap_archive","GB:midhope_verified"):q={"status":"archive_disposition_proposed","gate":GATES[sid],"historicalEvidenceRetained":True,"noUnilateralClosure":True}
        elif sid=="FR:electroverse_status":q={"status":"quota_deferred","gate":GATES[sid],"statusRequests":0}
        else:q={"status":"blocked","gate":GATES[sid]}
        r.update(globalResolution=q,newExecution=sid in proofs)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":106,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":29,"activeRemaining":21,"installed":106,"newExecutions":3,"outcomes":{s:rows[s]["globalResolution"]["status"] for s in sorted(active)},"ebsCandidate":ca,"liveJobs":["live-swiss-official","live-atlas","live-waat"],"publication":False})
