#!/usr/bin/env python3
"""Verify the exact AVIA scoped candidate against official national identities.
No AVIA requests; no strict collection receipt or automatic publication.
"""
import argparse,json,math,os,sys,hashlib
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,write,REPO_ID
from scripts.v9_g2_atlante_avia_scope import fetch_national,national_index,norm
REQUEST=ROOT/"migration/v9/g2-atlante-renewal-avia-final-request.json"
def need(ok,reason):
    if not ok:raise ValueError(reason)
def verify_candidate(c,r,n):
    need(c["scope"]=="national_exact_only_unpublished" and c["publication"] is False and c["nationalSha256"]==r["national"]["sha256"] and c["sourceGeneratedAt"]==r["currentCollectionAt"],"candidate_provenance")
    scope=r["currentCollection"]
    need(r["sourceId"]=="CH:avia_guest" and r["publication"] is False and r["status"]=="complete_national_scope_with_unresolved_detail_404" and scope["candidateNationalScopeOnly"] and scope["exactNationalCoverageComplete"] and scope["mapErrors"]==0 and scope["invalidPriceRows"]==0,"scope_contract")
    failures=c["unresolvedFailureClasses"]
    need(failures==scope["failureClasses"] and len(failures)==1 and all(f["stage"]=="detail" and f["httpStatus"]==404 and f["exactNationalStationId"] is False and f["failedEvseInNational"] is False and f["hasPricedGuestRows"] is False for f in failures),"isolated_404_contract")
    keys=set();ids={};stations=set();prices=Counter()
    for x in c["connectors"]:
        e=x.get("evseId");k=(e,x.get("connectorInternalId"));p=x.get("price") or {};v=p.get("pricePerKwhInclVat")
        need(all(isinstance(y,str) and y for y in k) and k not in keys and norm(e).startswith("CHAVI") and type(v) in (float,int) and math.isfinite(v) and v>=0 and p.get("currency")=="CHF","connector_contract")
        keys.add(k);ne=norm(e)
        need(ne not in ids or ids[ne]==e,"normalized_collision")
        ids[ne]=e;stations.add(x.get("locationUuid"));prices[str(v)]+=1
    need(len(keys)==scope["connectorRows"] and len(ids)==scope["guestEvse"],"candidate_counts")
    present=set(ids);current=set(n)
    return {"nationalEvse":len(current),"candidateEvse":len(present),"exactMatched":len(present&current),"missing":len(current-present),"guestOnly":len(present-current),"complete":bool(current) and present==current,"connectorCount":len(keys),"guestLocationCount":len(stations),"priceCountsChf":dict(prices),"unresolvedFailureClasses":failures,"failureOutsideNationalProven":False}
def main(out):
    p=json.loads(REQUEST.read_bytes())["avia"];result={"sourceId":"CH:avia_guest","status":"unresolved","publication":False,"supplierCalls":0,"liveRenewalQualified":False}
    try:
        a=gh("actions/artifacts/"+str(p["artifactId"]));run=a["workflow_run"]
        need(not a["expired"] and a["digest"]=="sha256:"+p["zipSha256"] and run["id"]==p["runId"] and run["head_sha"]==p["headSha"] and run["repository_id"]==REPO_ID,"artifact_origin")
        b=gh("actions/artifacts/"+str(p["artifactId"])+"/zip",binary=True);need(len(b)==a["size_in_bytes"],"artifact_size")
        with check_zip(b,p["zipSha256"]) as z:
            need(set(z.namelist())=={"result.json","scoped-candidate.json"},"artifact_entries")
            cb=z.read("scoped-candidate.json");need(sha(cb)==p["candidateSha256"],"candidate_hash")
            c=json.loads(cb);r=json.loads(z.read("result.json"))
        for k in ("GH_TOKEN","GITHUB_TOKEN"):os.environ.pop(k,None)
        raw,doc=fetch_national();n=national_index(doc)
        result["national"]={"sha256":sha(raw),"sameAsCollection":sha(raw)==c["nationalSha256"],"bytes":len(raw)}
        result["coverage"]=verify_candidate(c,r,n)
        result["sourceCollectionAt"]=c["sourceGeneratedAt"];result["sourceArtifact"]=p["artifactId"]
        if result["coverage"]["complete"]:
            result["status"]="national_exact_scope_candidate_validated"
            # Preserve public national identity subset, not raw payload or credentials.
            write(out/"national-avia-identity.json",{"sourceSha256":sha(raw),"evse":[{"id":n[k][0],"stationId":n[k][1]} for k in sorted(n)]})
            (out/"scoped-candidate.json").write_bytes(cb)
        else:result["status"]="national_changed_or_coverage_incomplete"
    except Exception as e:
        result.update(status="validation_failed",exceptionType=type(e).__name__)
        if isinstance(e,ValueError) and str(e).replace("_","").isalpha():result["rule"]=str(e)
    finally:
        write(out/"result.json",result);print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True);main(a.out)
