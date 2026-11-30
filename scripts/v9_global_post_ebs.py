#!/usr/bin/env python3
"""Carry exact proofs after EBS install; refresh dependency ledger, no supplier I/O."""
import json
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_final_residual import index_registry,coverage

def audit(out,plan,git):
    a=plan["postEbsAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); prior=old["rows"]
        need(old["installed"]==106 and old["publication"] is False,"prior_scope")
        need(len(prior)==len({r["source"] for r in prior})==29,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"prior_rows")
        candidate=z.read("v9-scheduled-ebs-reviewed.yml")
        ca=json.loads(z.read("ebs-schedule-candidate.json"))
        need(ca["status"]=="PASS" and ca["sources"]==a["installedNow"] and sha(candidate)==ca["candidateSha256"],"ebs_candidate")
    base=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml")
    need(base.encode()==candidate,"exact_installed_workflow")
    rows={r["source"]:dict(r,newExecution=False) for r in prior if r["source"] not in a["installedNow"]}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(rows)==28 and len(active)==20 and active==set(a["sources"]),"all20_scope")
    proofs={}
    for mode,p in a["liveProofs"].items():
        with archive(a["runId"],a["headSha"],p["artifactId"],p["sha256"],p["bytes"]) as z:
            q=json.loads(z.read("proof.json"))
            need(q["mode"]==mode and q["publication"] is False and q["admitted"] is False,"diagnostic_scope")
            proofs[mode]=q
    atlas=proofs["atlas"];waat=proofs["waat"];official=proofs["official"]
    need(atlas["providerLimitHalted"] and atlas["rows"]["CH*CCI"]["reason"]=="atlas_provider_limit_429","atlas_limit")
    need(waat["status"]=="blocked" and waat["exceptionType"]=="RuntimeError","waat_failure")
    need(official["retrievedPages"]==7 and official["pageCount"]==8 and official["automaticTariffAdmission"]==0,"official_scope")
    by=index_registry(base)
    aggregators={"CH:swiss_bundle":{"CH:swiss_bundle","CH:swiss_integration"},"FR:canonical":{"FR:canonical","FR:treated_reliability"},"FR:treated_reliability":{"FR:treated_reliability"}}
    for sid,exclude in aggregators.items():
        r=rows[sid];prior_cov=r["allRemainingQualification"]["specific"]["bindingCoverage"]
        required={p:v["signedSha256"] for p,v in prior_cov["paths"].items()}
        cov=coverage(required,by,exclude)
        need(cov["required"]==prior_cov["required"] and cov["currentGenerationVerified"] is False,"coverage_scope")
        missing=cov["missingConfigured"]
        r.update(newExecution=True,postEbsReview={"status":"current_candidate_ledger","bindingCoverage":cov,"previousConfigured":prior_cov["withConfiguredCandidate"],"missingWithoutHistoricalOwner":[p for p in missing if not cov["paths"][p]["allCandidates"]],"ambiguousConfigured":[p for p,v in cov["paths"].items() if len(v["configuredCandidates"])>1],"freshBindingsVerified":False})
    swiss={"CH:cci_move":"CH*CCI","CH:mmn_move":"CH*CCI","CH:soc_move":"CH*SOC","CH:cpi_finalization":"CH*CPI","CH:iwb_basel":"CH*IWB","CH:easy_closeouts":"CH*SOC"}
    for sid,op in swiss.items():
        rows[sid]["postEbsReview"]={"status":"atlas_provider_limit_deferred","providerOutcome":atlas["rows"][op],"artifactId":a["liveProofs"]["atlas"]["artifactId"],"retryNotLaunched":True,"admitted":False}
    for sid,pages in official["sources"].items():
        q=rows[sid].setdefault("postEbsReview",{})
        q["officialEvidence"]={"artifactId":a["liveProofs"]["official"]["artifactId"],"pages":[{"url":url,"status":p["status"],"textSha256":p.get("textSha256"),"httpStatus":p.get("httpStatus")} for url,p in pages.items()],"exactFeesAndIdentityStillRequired":True,"admitted":False}
        q.setdefault("status","official_evidence_review_pending")
    rows["FR:waat_monta_public"]["postEbsReview"]={"status":"browser_toolchain_retry_separate_job","previousArtifact":a["liveProofs"]["waat"]["artifactId"],"trace":waat.get("trace",[]),"candidateNotAdmitted":True}
    for sid,r in sorted(rows.items()):
        r.setdefault("postEbsReview",{"status":"prior_gate_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"activeRemaining":20,"installed":107,"installedCandidateSha256":ca["candidateSha256"],"newExecutions":3,"outcomes":{s:rows[s]["postEbsReview"]["status"] for s in sorted(active)},"liveJobs":["live-waat"],"publication":False})
