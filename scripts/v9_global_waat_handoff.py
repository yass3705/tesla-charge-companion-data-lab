#!/usr/bin/env python3
"""Materialize a versioned, disjoint WAAT evidence package for CLI integration."""
import json,collections
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need

def audit(out,plan,git):
    a=plan["waatHandoffAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); prior=old["rows"]
        need(old["installed"]==107 and old["publication"] is False,"prior_scope")
        need(len(prior)==len({r["source"] for r in prior})==28 and all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in prior}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(active)==20 and active==set(a["sources"]),"scope")
    r=rows["FR:waat_monta_public"];q=r["exactWaatReview"]
    need(q["negativeControlsPassed"] and q["fullTariffAdmission"]==0 and q["publication"] is False,"waat_candidate_scope")
    by=collections.defaultdict(list)
    for x in q["evseLedger"]:
        need(x["rankable"] is False,"unadmitted_only")
        if x["identityStatus"]!="exact_candidate":name="unresolved-identity"
        else:
            c=x["costEvidence"];p=c["projection"]
            need(c["energyRuleSimple"] and p["knownComponentTypes"] and p["currency"]=="eur" and len(p["energyValues"])==1,"energy_scope")
            name="energy-only" if c["classification"]=="energy_only_candidate" else "additional-components"
        by[name].append(x)
    need({k:len(v) for k,v in by.items()}=={"energy-only":901,"additional-components":323,"unresolved-identity":341},"partition_scope")
    ids=[x["evseId"] for v in by.values() for x in v];need(len(ids)==len(set(ids))==1565,"partition_evse_identity")
    handoff=out/"waat-cli-candidate";files={}
    for name,v in sorted(by.items()):
        path=handoff/(name+".json")
        write(path,{"schemaVersion":1,"country":"FR","source":"FR:waat_monta_public","operatorPrefix":"FR*WA2","acquisitionArtifactId":q["artifactId"],"identityProofArtifactId":a["artifactId"],"scope":name,"publication":False,"admitted":False,"rows":v})
        files[path.name]={"sha256":sha(path.read_bytes()),"bytes":path.stat().st_size,"rows":len(v)}
    write(handoff/"manifest.json",{"schemaVersion":1,"source":"FR:waat_monta_public","files":files,"rankAdmission":0,"runtimeCostVerified":False,"sameTimeNarrowParity":False,"reservationSeparate":True,"proposedCliAcceptance":["verify direct-only exact IRVE EVSE and connector binding against current generation","compare existing 3-channel ranking; do not overwrite unresolved or last-good","verify VAT/mandatory fees/time and rounding semantics before ranking","keep 341 unmatched and unverified cases outside new admission","preserve old narrow recurring route until equivalence or explicit cutover"],"publication":False})
    r.update(newExecution=True,handoffReview={"status":"cli_evidence_package_ready","files":files,"manifestSha256":sha((handoff/"manifest.json").read_bytes()),"runtimeParityPending":True,"admitted":False})
    rows["FR:izivia_fast"]["handoffReview"]={"status":"separate_live_irve_bound_candidate","job":"live-izivia-irve","noNewStationAdmission":True}
    for sid,r in sorted(rows.items()):
        r.setdefault("handoffReview",{"status":"prior_gate_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"activeRemaining":20,"installed":107,"newExecutions":1,"liveJobs":["live-izivia-irve"],"outcomes":{s:rows[s]["handoffReview"]["status"] for s in sorted(active)},"publication":False})
