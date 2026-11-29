#!/usr/bin/env python3
"""One-shot public source qualification and exact archived AVIA packaging."""
import argparse,gzip,json,os,re,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,write,REPO_ID
from scripts.v9_g2_operator_unification import restore_receipt,need,read,avia
from scripts.plenitude_official import fetch,text_from_html,norm,now_iso
PLAN=ROOT/"migration/v9/g2-operator-country-expansion-request.json"
def save(out,name,doc):
    raw=gzip.compress((json.dumps(doc,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode(),mtime=0)
    need(json.loads(gzip.decompress(raw))==doc,"lossless_roundtrip")
    path=out/name;path.write_bytes(raw)
    return {"file":name,"sha256":sha(raw),"bytes":len(raw)}
def archive(a):
    meta=gh("actions/artifacts/"+str(a["artifactId"]));o=meta["workflow_run"]
    need(not meta["expired"] and meta["digest"]=="sha256:"+a["artifactZipSha256"] and o["id"]==a["runId"] and o["head_sha"]==a["headSha"] and o["repository_id"]==REPO_ID,"archive_origin")
    raw=gh("actions/artifacts/"+str(a["artifactId"])+"/zip",binary=True)
    need(len(raw)==a["artifactZipBytes"]==meta["size_in_bytes"],"archive_size")
    docs={}
    with check_zip(raw,a["artifactZipSha256"]) as z:
        need(set(z.namelist())=={f["file"] for f in a["files"]}|{"result.json"},"archive_entries")
        for f in a["files"]:
            b=z.read(f["file"]);need(sha(b)==f["sha256"] and len(b)==f["bytes"],"archive_file")
            d=json.loads(gzip.decompress(b));need(set(d["countryComponents"])==set(f["countries"]),"archive_countries");docs[f["operator"]]=d
    return docs
def avia_bundle(out,p):
    original=read(ROOT/"migration/v9/g2-operator-unification-request.json")
    with tempfile.TemporaryDirectory() as tmp:
        stage=Path(tmp);proof=avia(stage,original)
        fr=stage/"fr";fr.mkdir();r=restore_receipt(p["aviaFrenchReceipt"],fr)
        need(r["sourceId"]=="FR:avia_picoty_extract","fr_source_identity")
        swiss=original["avia"];raw=gh("actions/artifacts/"+str(swiss["artifactId"])+"/zip",binary=True)
        with check_zip(raw,swiss["zipSha256"]) as z:
            c=json.loads(z.read("scoped-candidate.json"));n=json.loads(z.read("national-avia-identity.json"))
        pr=read(stage/"avia-scope-proof.json")
        need(pr["evse"]==591 and pr["strictRenewalQualified"] is False,"scope")
        d={"schemaVersion":1,"operator":"AVIA family","countryComponents":{"FR":{"avia_volt_picoty_irve_extract":read(fr/p["aviaFrenchFile"]),"avia_volt_picoty_station_index":read(fr/p["aviaFrenchIndex"])},"CH":{"avia_guest_national_exact_candidate":c,"national_identity":n}},"provenanceByCountry":{"FR":{"sourceId":r["sourceId"],"sourceRun":r["runId"],"sourceArtifact":r["artifactId"],"files":[f for f in r["files"] if f["path"] in (p["aviaFrenchFile"],p["aviaFrenchIndex"])]},"CH":{"sourceId":"CH:avia_guest","sourceRun":swiss["runId"],"sourceArtifact":swiss["artifactId"],"scopeProof":pr}},"interpretation":"Common file envelope only. Distinct country/operator identities and channels preserved. FR inventory/raw tariff text is not a validated direct offer; CH exact national candidate is not a strict renewal.","publication":False}
        return {"operator":"AVIA","countries":["FR","CH"],"status":"candidate_packaged",**save(out,"avia_multicountry.json.gz",d)}
def italy(text):
    # Anchored to the Italian owned-network rows, not a promotion or foreign table.
    t=norm(text)
    need("charging points owned by plenitude" in t and "other operators" in t,"owned_network_scope")
    specs=[("quick","0[,.]65",r"ac charging point\s+up to 22\s*kw",0.65),("fast","0[,.]85",r"dc charging point\s+up to 75\s*kw",0.85),("fast\\+\s*/\s*ultra fast","0[,.]90",r"dc charging point\s+more than or equal to 75\s*kw",0.90)]
    result=[]
    for label,price,scope,amount in specs:
        pat=r"(?<![a-z])"+label+r"\s+"+price+r"\s*€\s*/\s*kwh\s+in italy\s+"+scope+r"\s+60 minutes free parking after charging"
        need(re.search(pat,t) is not None,"italian_tariff_row_not_confirmed")
        result.append({"class":label if amount!=0.90 else "Fast+/Ultra Fast","pricePerKwh":amount,"currency":"EUR","graceMinutesAfterCharging":60})
    return {"country":"IT","scope":"owned network Pay Per Use","rows":result,"boundary75Kw":"station/app class required","additionalFees":"unqualified; no full-cost admission","thirdPartyRoamingIncluded":False,"publicationStatus":"candidate_energy_rates_only"}
def main(out):
    p=read(PLAN);rows=[];probes={};docs={}
    try:docs=archive(p["previousArtifact"]);rows.append({"status":"previous_archive_verified","operators":sorted(docs)})
    except Exception as e:rows.append({"status":"previous_archive_blocked","exceptionType":type(e).__name__})
    try:rows.append(avia_bundle(out,p))
    except Exception as e:rows.append({"operator":"AVIA","status":"blocked","exceptionType":type(e).__name__})
    for country,url in p["sources"].items():
        try:
            status,raw=fetch(url);need(status==200,"http_status")
            t=text_from_html(raw)
            probes[country]={"url":url,"status":status,"bodySha256":sha(raw.encode()),"observedAt":now_iso(),"qualification":"source_reachable_not_runtime_tariff"}
            if country=="IT":
                item=italy(t);item["sourceEvidence"]=probes[country]
                need("Plenitude" in docs,"base_archive_missing")
                d=docs["Plenitude"];need("IT" not in d["countryComponents"],"duplicate_it")
                d["countryComponents"]["IT"]={"official_energy_rates_candidate":item};d["provenanceByCountry"]["IT"]={"official_energy_rates_candidate":probes[country]}
                rows.append({"operator":"Plenitude","status":"candidate_energy_only","countries":sorted(d["countryComponents"]),**save(out,"plenitude_multicountry.json.gz",d)})
            else:
                probes[country]["qualification"]="source_discovery_only_no_price_inferred"
                probes[country]["lidlPlusMentioned"]="lidl plus" in norm(t)
                probes[country]["energyUnitMentioned"]="kwh" in norm(t)
        except Exception as e:
            probes.setdefault(country,{"url":url})["errorType"]=type(e).__name__
            probes[country]["qualification"]="unqualified"
    rows.append({"operator":"Lidl","status":"new_countries_pending_tariff_identity_and_channel_proof","existingCountries":["FR","CH"],"targets":["BE","NL","DE","LU"],"luxembourg":"collection only; national runtime not in current nine-country scope"})
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"publication":False,"runtimeAdmission":False,"rows":rows,"publicSourceProbes":probes}
    write(out/"result.json",result);print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);p=a.parse_args();p.out.mkdir(parents=True,exist_ok=True);main(p.out)
