#!/usr/bin/env python3
"""Bind retained Swiss official tariff evidence to exact national identities, no new admission."""
import collections,json,tempfile,unicodedata,re
from pathlib import Path
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_next_residual import signed
from scripts.v9_global_parent_chains import err
from scripts.v9_global_recurring_chains import national
from scripts.swiss_national_input import operator_records
ROOT=Path(__file__).resolve().parents[1]
def norm(v):
    return re.sub(r"[^a-z0-9]","",unicodedata.normalize("NFKD",str(v or "")).encode("ascii","ignore").decode().lower())
def page(p,needles):
    need(p["status"]=="retrieved_review_required","official_page_unavailable")
    text=" ".join(p["priceContext"])
    need(all(t in text for t in needles),"official_tariff_context")
    return p["textSha256"]
def same_address(r,old):
    a=r.get("Address") or {}
    return bool(norm(old.get("city"))) and norm(a.get("City"))==norm(old.get("city")) and bool(norm(old.get("street"))) and norm(a.get("Street"))==norm(old.get("street"))
def power(r):
    vals=[]
    for f in r.get("ChargingFacilities") or []:
        v=f.get("power")
        if type(v) in (int,float) and v>0:vals.append(v)
        elif isinstance(v,str):
            try:
                x=float(v)
                if x>0:vals.append(x)
            except ValueError:pass
    return max(vals) if vals else None
def review(sid,stage,groups,official,ns):
    rec=signed(sid,stage)
    specs={
      "CH:ebs_closeout":("CH*EBS","data/switzerland/ebs-ecarup-direct-tariffs.json"),
      "CH:iwb_basel":("CH*IWB","data/switzerland/iwb-official-basel-overlay.json"),
      "CH:ail_emoti":("CH*AIL","data/switzerland/ail-emoti-official-direct-tariffs.json"),
      "CH:plenitude_closeout":("CH*PLN","data/switzerland/plenitude-official-direct-tariffs.json")}
    op,path=specs[sid];old=json.loads((stage/path).read_bytes());need(old["operatorId"]==op,"operator_scope")
    current,amb=operator_records(groups,op);ledger=[];pages=official["sources"][sid]
    if sid=="CH:ebs_closeout":
        url="https://parkhaushofmatt.ch/tarife/"
        evidence=page(pages[url],["Ladetarif Elektrofahrzeuge (Parkdeck 2) CHF 0.47 pro kWh"])
        for eid in ("CH*EBS*E123*0004","CH*EBS*E123*0005","CH*EBS*E123*0009"):
            r=current.get(eid);a=(r or {}).get("Address") or {}
            exact=r is not None and eid not in amb and norm(a.get("Street"))=="parkhaushofmatt" and norm(a.get("City"))=="schwyz"
            state="exact_location_energy_candidate" if eid.endswith("0004") and exact else "not_renewed"
            ledger.append({"evseId":eid,"state":state,"currency":"CHF","energyPrice":0.47 if state=="exact_location_energy_candidate" else None,"parkingSeparateAndIncomplete":True,"rankable":False})
        policy={"hofmattTextSha256":evidence,"mythenforumStatus":pages["https://mythenforum.ch/parking/"]["status"],"sahliArchivedNotRenewed":True}
    elif sid=="CH:iwb_basel":
        url="https://www.iwb.ch/servicecenter/oeffentliches-ladenetz/mobilitaet-tarife"
        evidence=page(pages[url],["Allmend Basel-Stadt","AC 48 Rp. Keine","DC bis 50 kW 60 Rp.","Nach 150 Minuten: 15 Rp. pro Minute","DC bis 150 kW 64 Rp.","Nach 60 Minuten: 25 Rp. pro Minute","Einmalbezahlung mit Kreditkarte oder TWINT"])
        for o in old["evses"]:
            eid=o["evseId"];r=current.get(eid);p=power(r or {})
            exact=bool(r) and eid not in amb and same_address(r,o) and p==o["powerKw"]
            k=o.get("energyType");rate=0.48 if k=="AC" else 0.60 if k=="DC" and p is not None and p<=50 else 0.64 if k=="DC" and p is not None and p<=150 else None
            exact=exact and rate is not None and rate==o.get("pricePerKwh")
            ledger.append({"evseId":eid,"state":"historical_exact_scope_price_reconfirmed" if exact else "scope_not_corroborated","nationalPowerKw":p,"historicalPowerKw":o["powerKw"],"historicalRule":o,"rankable":False})
        policy={"textSha256":evidence,"allmendOnly":True,"noExtensionToOtherBaselSites":True,"blockingFeeBasisRuntimeReview":True}
    elif sid=="CH:ail_emoti":
        network=page(pages["https://www.ail.ch/aziende/elettricita/prodotti/mobilita-elettrica.html"],["emotì"])
        ev=page(pages["https://www.emoti.swiss/prezzi/"],["≤ 22kW : CHF 0,54 / kWh","≤ 22kW : CHF 0,39 / kWh","> 22kW : CHF 0,74 / kWh","> 22kW : CHF 0,59 / kWh","CHF 96.-","Verificare sull’app condizioni e tariffe"])
        for o in old["evses"]:
            eid=o["evseId"];r=current.get(eid);p=power(r or {})
            exact=bool(r) and eid not in amb and same_address(r,o) and p==o["powerKw"] and p<=22
            ledger.append({"evseId":eid,"state":"energy_scope_only" if exact else "scope_not_corroborated","nationalPowerKw":p,"historicalPowerKw":o["powerKw"],"nonMemberPrice":0.54 if exact else None,"memberPrice":0.39 if exact else None,"parkingPenaltyUnknown":True,"rankable":False})
        policy={"networkTextSha256":network,"priceTextSha256":ev,"annualMemberFeeChf":96,"sitePenaltyNotInferred":True}
    else:
        for o in old.get("classifiedNoPublicDirectTariff",[]):
            eid=o["evseId"];r=current.get(eid)
            exact=bool(r) and eid not in amb and r.get("Accessibility")=="Restricted access" and r.get("AuthenticationModes")==[]
            ledger.append({"evseId":eid,"state":"restricted_national_context_candidate" if exact else "restriction_not_corroborated","rankable":False})
        for o in old.get("evses",[]):
            ledger.append({"evseId":o["evseId"],"state":"tariff_not_renewed","rankable":False})
        for o in old.get("unresolved",[]):
            ledger.append({"evseId":o["evseId"],"state":"unresolved","rankable":False})
        policy={"officialPages":{u:x["status"] for u,x in pages.items()},"noItalianTariffExtrapolation":True,"freshRestrictionsRequired":True}
    need(len({r["evseId"] for r in ledger})==len(ledger),"ledger_unique")
    return {"status":"exact_scope_evidence_candidate","source":sid,"sourceArtifactId":rec["artifactId"],"nationalSha256":ns,"nationalEvseCount":len(current),"counts":dict(collections.Counter(r["state"] for r in ledger)),"rows":ledger,"policy":policy,"freshNationalAcquisition":False,"automaticTariffAdmission":0,"publication":False}

def audit(out,plan,git):
    a=plan["swissScopeAudit"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json")); prior=old["rows"]
        need(old["installed"]==107 and old["publication"] is False,"prior_scope")
        need(len(prior)==len({r["source"] for r in prior})==28 and all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"prior_rows")
    p=a["official"]
    with archive(a["officialRunId"],a["officialHeadSha"],p["artifactId"],p["sha256"],p["bytes"]) as z:
        official=json.loads(z.read("proof.json"))
        need(official["mode"]=="official" and official["publication"] is False and official["automaticTariffAdmission"]==0,"official_scope")
    rows={r["source"]:dict(r,newExecution=False) for r in prior}
    active={s for s,r in rows.items() if r["status"]!="preserved_disposition"}
    need(len(active)==20 and active==set(a["sources"]),"scope")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);n=root/"national";n.mkdir()
        pin,m=national(n);groups=json.loads(pin.read_bytes())["EVSEData"]
        for sid in ("CH:ebs_closeout","CH:iwb_basel","CH:ail_emoti","CH:plenitude_closeout"):
            try:q=review(sid,root/sid.replace(":","_"),groups,official,m["sha256"])
            except Exception as e:q={"status":"blocked",**err(e)}
            rows[sid].update(newExecution=True,swissScopeReview=q)
    for sid,r in sorted(rows.items()):
        r.setdefault("swissScopeReview",{"status":"prior_gate_preserved"})
        write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"activeRemaining":20,"installed":107,"newExecutions":4,"liveJobs":["live-qovoltis-diagnostic"],"outcomes":{s:rows[s]["swissScopeReview"]["status"] for s in sorted(active)},"publication":False})
