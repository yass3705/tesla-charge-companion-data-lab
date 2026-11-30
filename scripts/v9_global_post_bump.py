#!/usr/bin/env python3
"""Carry forward exact installed Bump proof, Atlante payload, and remaining gates."""
import gzip,http.client,io,json,tempfile,urllib.error
from pathlib import Path
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_ecarup_live_chain import fetch_rows
from scripts.atlante.extract_atlante import validate_unified
from scripts.v9_global_final_residual import GATES
def transport_test():
    class Response(io.BytesIO):
        status=200
    waits=[];calls=[]
    def get(req,**kw):
        calls.append(req.full_url)
        if len(calls)<3:raise http.client.IncompleteRead(b"partial")
        return Response(b"[]")
    data,retries=fetch_rows("https://example.invalid",get=get,sleep=waits.append)
    need(data==[] and retries==2 and len(calls)==3 and waits==[5,15],"transport_retry_budget")
    calls.clear();waits.clear()
    def limit(req,**kw):
        calls.append(req.full_url);raise urllib.error.HTTPError(req.full_url,429,"rate limit",None,None)
    try:fetch_rows("https://example.invalid",get=limit,sleep=waits.append)
    except urllib.error.HTTPError:pass
    else:raise ValueError("rate_limit_accepted")
    need(len(calls)==1 and waits==[],"rate_limit_retried")
    calls.clear()
    def truncated(req,**kw):
        calls.append(req.full_url);raise http.client.IncompleteRead(b"partial")
    try:fetch_rows("https://example.invalid",get=truncated,sleep=waits.append)
    except http.client.IncompleteRead:pass
    else:raise ValueError("truncation_accepted")
    need(len(calls)==3 and waits==[5,15],"unbounded_retry")
    return {"status":"transport_retry_pass","delaysSeconds":[5,15],"maxAttempts":3,"http429Retries":0,"supplierCalls":0}
def audit(out,plan,git):
    a=plan["postBumpAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rows=old["rows"]
        need(old["installed"]==101 and old["publication"] is False,"prior_scope")
        need(len(rows)==len({r["source"] for r in rows})==34,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_rows")
        prev=json.loads(z.read("bump-schedule-candidate.json"));candidate=z.read("v9-scheduled-bump-reviewed.yml")
        need(prev["sources"]==["FR:bump_tariffs"] and prev["status"]=="PASS" and sha(candidate)==prev["candidateSha256"],"bump_candidate")
    need(git("show",plan["base"]+":.github/workflows/v9-scheduled.yml").encode()==candidate,"installed_exact")
    rows={r["source"]:dict(r,newExecution=False) for r in rows}
    write(out/"installed/FR_bump_tariffs.json",rows.pop("FR:bump_tariffs"))
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(rows)==33 and len(active)==25 and active==set(GATES)-{"FR:bump_tariffs"},"remaining_scope")
    def proof(key):
        r=a[key]
        with archive(a["runId"],a["headSha"],r["artifactId"],r["sha256"],r["bytes"]) as z:return json.loads(z.read("proof.json"))
    e=proof("ecarup");atl=proof("atlante")
    need(e["status"]=="blocked" and e["exceptionType"]=="IncompleteRead","ecarup_transport_origin")
    need(atl["status"]=="fresh_unified_payload_pass_cli_parity_pending" and atl["freshAcquisition"] is True,"atlante_live")
    r=a["atlantePayload"]
    with archive(a["runId"],a["headSha"],r["artifactId"],r["sha256"],r["bytes"]) as z:
        need(z.namelist()==["atlante_direct_fr_it.json.gz"],"atlante_single_file")
        b=z.read(z.namelist()[0]);need(sha(b)==atl["sha256"],"atlante_payload_sha")
        reports=validate_unified(json.loads(gzip.decompress(b)))
        need(set(reports)=={"FR","IT"},"atlante_country_scope")
        for country,q in reports.items():
            need(atl["countries"][country]=={"stations":q["inventoryStations"],"connectors":q["connectorCount"],"pricedConnectors":q["pricedConnectors"],"unpricedConnectors":q["unpricedConnectors"]},"atlante_counts")
    rows["FR:atlante_fr_it"].update(resolution={"status":"fresh_unified_payload_verified_cli_pending","proof":atl,"artifactId":r["artifactId"],"noCountrySubfiles":True},newExecution=True)
    t=transport_test()
    for sid in ("CH:ecarup_owner","CH:ecarup_coordinate","CH:ecarup_finalization","CH:ewo_ecarup"):
        rows[sid].update(resolution={"status":"transport_retry_qualified_live_pending","previousLiveProof":e,"fixture":t,"job":"live-ecarup"},newExecution=True)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":102,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":33,"activeRemaining":25,"installed":102,"newExecutions":5,"atlante":atl,"ecarupTransport":t,"outcomes":{s:rows[s]["resolution"]["status"] for s in sorted(active)},"publication":False})
