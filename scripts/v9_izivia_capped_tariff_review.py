#!/usr/bin/env python3
"""Offline review of the newly captured IZIVIA FAST capped public tariff, no admission."""
import collections,gzip,json,math,re,tempfile
from decimal import Decimal,ROUND_CEILING
from pathlib import Path
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_next_residual import signed
from scripts.v9_izivia_irve_candidate import norm
from v9_rebuild import france_irve as fr,izivia_fast as iz

TEXT_SHA="2ff6a0a87304d805d4036b5af02ee16c75218af7cfe8ee9becd0eab72a25f51a"
WINDOWS=[("00:00","09:00","0.35"),("09:00","11:00","0.30"),("11:00","15:00","0.35"),("15:00","17:00","0.30"),("17:00","24:00","0.35")]

def reviewed_text(row):
    t=row.get("directRawPricing") or []
    return len(t)==1 and sha(t[0].encode())==TEXT_SHA

def example_cost(start,kwh,minutes):
    # Reference scenarios only, within the same local calendar day.
    # No claim about midnight, external parking or unverified billing semantics.
    h,m=map(int,start.split(":"));begin=h*60+m
    need(0<=h<24 and 0<=m<60,"example_start")
    kwh=Decimal(str(kwh));minutes=Decimal(str(minutes))
    need(kwh.is_finite() and minutes.is_finite() and kwh>=0 and minutes>=0 and Decimal(begin)+minutes<1440,"example_scope")
    rate=Decimal("0.30" if 540<=begin<660 or 900<=begin<1020 else "0.35")
    energy=kwh.to_integral_value(rounding=ROUND_CEILING)*rate
    time=max(Decimal(0),minutes.to_integral_value(rounding=ROUND_CEILING)-60)*Decimal("0.30")
    return {"startLocal":start,"kwh":str(kwh),"connectedMinutes":str(minutes),"energyEur":str(energy),"timeEur":str(time),"uncappedEur":str(energy+time),"cappedEur":str(min(Decimal("50"),energy+time))}

def tests():
    inputs=[("09:00",40,60,"12.00"),("11:00",40,60,"14.00"),("15:00",40,60,"12.00"),("17:00",40,60,"14.00"),("10:59",40.1,60.1,"12.60"),("08:59",40,61,"14.30"),("12:00",100,120,"50"),("12:00",200,20,"50"),("15:00",0,61,"0.30")]
    results=[]
    for start,kwh,minutes,expected in inputs:
        q=example_cost(start,kwh,minutes)
        need(Decimal(q["cappedEur"])==Decimal(expected),"cap_reference_test")
        results.append(q)
    try:example_cost("23:55",10,10)
    except ValueError:pass
    else:raise ValueError("midnight_assumed")
    return results

def project(root,a,prior):
    p=a["proof"];c=a["candidate"]
    with archive(a["runId"],a["headSha"],p["artifactId"],p["sha256"],p["bytes"]) as z:
        proof=json.loads(z.read("proof.json"))
    need(proof["status"]=="official_irve_bound_candidate_pass" and proof["captureStatuses"]=={"direct_price_published":667} and proof["knownPricedStations"]==proof["newPricedCandidates"]==0 and proof["admitted"] is False,"capture_proof_scope")
    with archive(a["runId"],a["headSha"],c["artifactId"],c["sha256"],c["bytes"]) as z:
        manifest=json.loads(z.read("manifest.json"))
        need(manifest==proof and set(z.namelist())==set(proof["files"])|{"manifest.json"},"capture_manifest")
        for path,v in proof["files"].items():
            b=z.read(path);need(len(b)==v["bytes"] and sha(b)==v["sha256"],"capture_file_hash")
        capture=json.loads(gzip.decompress(z.read(str(iz.CAPTURE))))
        inventory=json.loads(gzip.decompress(z.read(str(iz.NATIONAL))))
        old=json.loads(z.read(str(iz.OFFERS)))
        need(sha(z.read(str(iz.NATIONAL)))==proof["inputSha256"],"signed_input_hash")
    need(not old["directOffers"] and len(old["policy"]["excludedStations"])==667 and all(x["reason"]=="unrecognized_direct_tariff" for x in old["policy"]["excludedStations"]),"old_fail_closed")
    need(len(capture["stations"])==len(inventory["stations"])==667,"capture_count")
    need(all(reviewed_text(r) for r in capture["stations"]),"exact_text")
    t=capture["stations"][0]["directRawPricing"][0]
    need(not reviewed_text({"directRawPricing":[t.replace("50€","51€")]}) and not reviewed_text({"directRawPricing":[t.replace("0,30€/min","0,40€/min")]}),"changed_tariff_rejected")
    national=root/"national";rec=signed("FR:irve_national",national);m=fr.validate_output(national)
    need(rec["artifactId"]==proof["irveArtifactId"] and rec["artifactSetSha256"]==proof["irveSetSha256"] and m["allSha256"]==proof["irveAllSha256"],"same_irve_generation")
    stations=json.loads(gzip.decompress((national/fr.STATIC/"all.json.gz").read_bytes()))
    dynamic=json.loads(gzip.decompress((national/fr.DYNAMIC).read_bytes()))
    excluded={norm(r["id_pdc_itinerance"]) for r in dynamic["records"]}
    active={norm(v) for v in dynamic["enServicePdcIds"]}
    n=collections.defaultdict(list)
    for r in stations:
        if re.fullmatch(r"FRIZFPFAST\d+",norm(r[0])):n[norm(r[0])].append(r)
    inp={r["stationId"]:r for r in inventory["stations"]}
    scope={r["stationId"]:r["state"] for r in proof["inputLedger"]}
    rows=[];stats=collections.Counter();counts=collections.Counter();seen=set()
    for r in capture["stations"]:
        sid=r["stationId"];need(sid in inp and len(n[sid])==1 and sid not in seen,"station_scope");seen.add(sid)
        row=n[sid][0];detail=r["mapDetail"]
        need(row[5]=="IZIVIA" and r["status"]=="direct_price_published" and r["pricingStatus"]==200 and r["candidateCount"]==1 and detail["id"]==r["mapId"] and detail["legacyId"]==r["legacyId"] and re.fullmatch(r"FR\*SOD\*P\*FAST\*"+sid.removeprefix("FRIZFPFAST")+r"\*[^*]*\*[^*]*\*[^*]*",r["legacyId"]),"official_station_identity")
        need(r["pdcIds"]==inp[sid]["pdcIds"] and set(r["pdcIds"])<=({norm(e) for g in row[8] for e in g[6]}-excluded),"same_pdc_input")
        # National inventory remains master. Match explicit Type 2/CCS and exact power;
        # never treat a CHAdeMO point as CCS, never manufacture EVSE identity from map counts.
        configs={(("AC","Type 2") if x["standard"]=="t2" else ("DC","CCS"),float(x["maxPowerInW"])/1000) for x in detail.get("chargingConnectorsStats",[]) if x.get("standard") in ("t2","combo_t2") and type(x.get("maxPowerInW")) in (int,float) and x["maxPowerInW"]>0 and x.get("totalConnectorCount",0)>0}
        matched=[];unmatched=[]
        for g in row[8]:
            plug="Type 2" if g[1].startswith("IRVE · Type 2 ") else "CCS" if g[1].startswith("IRVE · CCS ") else "unsupported"
            e=sorted({norm(v) for v in g[6]}-excluded)
            if not e:continue
            state="exact_connector_power_candidate" if ((g[2],plug),g[3]) in configs else "unverified_connector_or_power"
            q={"kind":g[2],"connector":plug,"powerKw":g[3],"evseIds":e,"explicitlyEnServiceOrOccupied":sorted(set(e)&active),"state":state}
            (matched if state=="exact_connector_power_candidate" else unmatched).append(q)
        state="known_exact_station_evse" if scope[sid]=="known_exact_station_evse" else "new_candidate_pending"
        need(scope[sid] in ("known_exact_station_evse","candidate_new_requires_official_identity"),"input_class")
        stats[state]+=1
        counts[state+"_with_config"]+=bool(matched)
        rows.append({"stationId":sid,"irveStationId":row[0],"scope":state,"mapId":r["mapId"],"distanceM":r["distanceM"],"officialIdentityVerified":True,"matchedConfigs":matched,"unmatchedConfigs":unmatched,"rankable":False})
    need(seen==set(inp) and stats=={"known_exact_station_evse":620,"new_candidate_pending":47},"review_count")
    return {"schemaVersion":1,"source":"FR:izivia_fast","status":"capped_tariff_evidence_candidate","sourceArtifactId":c["artifactId"],"nationalArtifactId":rec["artifactId"],"nationalSha256":m["allSha256"],"captureAt":capture["summary"]["capturedAt"],"textSha256":TEXT_SHA,"officialTariffText":t,"tariffEvidence":{"currency":"EUR","priceSelectionBasis":"session_start_local_time","timezone":"Europe/Paris","windows":[{"start":a,"end":b,"eurPerKwh":v} for a,b,v in WINDOWS],"energyRounding":"started_kwh","timeRounding":"started_minute","freeMinutes":60,"subsequentEurPerMinute":"0.30","maximumBilledEur":"50","capScope":"charging_session_candidate","midnightAndTimeBasisRuntimeReview":True,"externalParkingNotInferred":True},"referenceScenarios":tests(),"stationCounts":dict(stats),"matchedConfigStationCounts":dict(counts),"stations":rows,"fullTariffAdmission":0,"newStationAdmission":0,"runtimeParityPending":True,"publication":False}

def audit(out,plan,git):
    a=plan["iziviaCapAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); prior=old["rows"]
        need(old["installed"]==107 and old["publication"] is False,"prior_scope")
        need(len(prior)==len({r["source"] for r in prior})==28 and all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"prior_rows")
        waat=json.loads(z.read("waat-cli-candidate/manifest.json"))
        for path,v in waat["files"].items():
            b=z.read("waat-cli-candidate/"+path);need(sha(b)==v["sha256"] and len(b)==v["bytes"],"waat_cli_package")
        waatref={"artifactId":a["artifactId"],"manifestSha256":sha(z.read("waat-cli-candidate/manifest.json")),"files":waat["files"]}
    rows={r["source"]:dict(r,newExecution=False) for r in prior}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(active)==20 and active==set(a["sources"]),"scope")
    with tempfile.TemporaryDirectory() as t:q=project(Path(t),a,rows["FR:izivia_fast"])
    dest=out/"izivia-cli-candidate.json";write(dest,q)
    rows["FR:izivia_fast"].update(newExecution=True,capReview={k:v for k,v in q.items() if k!="stations"}|{"candidateSha256":sha(dest.read_bytes()),"candidateBytes":dest.stat().st_size})
    rows["FR:waat_monta_public"]["capReview"]={"status":"cli_handoff_verified",**waatref,"admitted":False}
    for sid,r in sorted(rows.items()):
        r.setdefault("capReview",{"status":"prior_gate_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"activeRemaining":20,"installed":107,"newExecutions":1,"outcomes":{s:rows[s]["capReview"]["status"] for s in sorted(active)},"publication":False})
