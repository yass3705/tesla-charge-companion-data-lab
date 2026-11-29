#!/usr/bin/env python3
"""Bounded public tariff qualification; one output per operator, no admission."""
import argparse,gzip,json,os,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,write,REPO_ID
from scripts.v9_g2_operator_unification import need,read
from scripts.v9_g2_operator_country_expansion import archive,save,italy
from scripts.plenitude_official import fetch,text_from_html,norm,now_iso
PLAN=ROOT/"migration/v9/g2-operator-tariff-qualification-request.json"
def text(s):
    return norm(s).replace("’","'").replace("−","-")
def require(t,*patterns):
    for p in patterns:need(re.search(p,t) is not None,"tariff_evidence_missing")
def offer(channel,ac,dc,hpc=None):
    v={"AC":ac,"DC":dc}
    if hpc is not None:v["HPC"]=hpc
    return {"channel":channel,"currency":"EUR","pricePerKwhByClass":v}
def lidl(country,raw):
    t=text(raw);promo=[];offers=[];notes=[]
    if country=="NL":
        require(t,r"lidl plus-tarief regulier-laadstation:\s*€?\s*0[.,]49\s*€?\s*/kwh\s*\(ac\)",r"lidl plus-tarief snel-laadstation:\s*€?\s*0[.,]55\s*€?\s*/kwh\s*\(dc\)",r"lidl\.nl-tarief regulier-laadstation:\s*€?\s*0[.,]55\s*€?\s*/kwh\s*\(ac\)",r"lidl\.nl-tarief snel-laadstation:\s*€?\s*0[.,]60\s*€?\s*/kwh\s*\(dc\)")
        offers=[offer("Lidl Plus",.49,.55),offer("direct_web",.55,.60)]
    elif country=="DE":
        require(t,r"discount-preis je kilowattstunde mit lidl plus betragt:\s*ac:\s*0[.,]29\s*€\s*je kwh\s*dc:\s*0[.,]44\s*€\s*je kwh\s*hpc:\s*0[.,]47\s*€\s*je kwh")
        offers=[offer("Lidl Plus",.29,.44,.47)]
        notes=["HPC vs DC class must be proven at EVSE; no inferred kW threshold","Direct web price not qualified; no substitution","Kaufland distinct physical operator"]
    elif country=="LU":
        require(t,r"tarif via lidl plus\s*:\s*ac:\s*0[.,]45\s*€\s*/kwh\s*&\s*dc:\s*0[.,]55\s*€\s*/kwh",r"tarif via lidl\.lu\s*:\s*ac:\s*0[.,]50\s*€\s*/kwh\s*&\s*dc:\s*0[.,]68\s*€\s*/kwh",r"contribution etatique de 0[.,]15\s*€\s*/kwh")
        offers=[offer("Lidl Plus",.45,.55),offer("direct_web",.50,.68)]
        notes=["Published Lidl Plus rates subject to stated state contribution; do not subtract or add without verifying applicability","Collection only; Luxembourg not V9 runtime country","June/July coupon historical, not baseline"]
    elif country=="BE":
        require(t,r"19 octobre au 30 novembre inclus",r"tarif normal",r"ac\s*\(normale\)\s*0[.,]38\s*€\s*0[.,]29\s*€\s*0[.,]27\s*€",r"dc\s*\(rapide\)\s*0[.,]55\s*€\s*0[.,]41\s*€\s*0[.,]39\s*€",r"coupon dans l.application gratuite\s*lidl plus")
        offers=[offer("Lidl Plus baseline",.38,.55)]
        promo=[{**offer("Lidl Plus coupon",.27,.39),"validFrom":"2026-10-19","validThroughInclusive":"2026-11-30","requiresCoupon":True,"timezone":"Europe/Brussels","neverDefault":True}]
        notes=["Belgian network press release; direct web price not qualified"]
    else:raise ValueError("country")
    return {"country":country,"operator":"Lidl","scope":"published country tariff rules; physical Lidl EVSE only after identity match","offers":offers,"promotions":promo,"notes":notes,"additionalFees":"not yet qualified","publicationStatus":"candidate_not_runtime_admitted"}
def plenitude(raw,existing):
    t=text(raw);item=italy(raw)
    require(t,r"60 minutes free parking from the end of your charging session",r"quick charging points.*?fee is €0[.,]12/min.*?23:00 and 07:00",r"fast charging points.*?fee is €0[.,]20/min",r"fast\+ and ultrafast charging points.*?fee is €0[.,]30/min",r"ac sockets on fast, fast\+ and ultrafast charging points will use the tariff applicable to the charging point",r"third-party operators.*?may be different")
    need(item["rows"]==existing["rows"],"energy_changed")
    item["blockingFee"]={"startsMinutesAfterChargingEnds":60,"Quick":{"EURPerMinute":.12,"nightExemption":"23:00-07:00"},"Fast":{"EURPerMinute":.20,"applies":"24h"},"Fast+/Ultra Fast":{"EURPerMinute":.30,"applies":"24h"}}
    item["classRule"]="Charging point class, including AC sockets on Fast equipment; exact 75 kW class from station/app, not inferred"
    item["additionalFees"]="operator blocking fee qualified; site-specific parking not inferred"
    item["publicationStatus"]="candidate_official_pay_per_use_rules"
    return item
def previous(p):
    a=gh("actions/artifacts/"+str(p["artifactId"]));o=a["workflow_run"]
    need(not a["expired"] and a["digest"]=="sha256:"+p["artifactZipSha256"] and o["id"]==p["runId"] and o["head_sha"]==p["headSha"] and o["repository_id"]==REPO_ID,"origin")
    raw=gh("actions/artifacts/"+str(p["artifactId"])+"/zip",binary=True);need(len(raw)==p["artifactZipBytes"]==a["size_in_bytes"],"size")
    docs={}
    with check_zip(raw,p["artifactZipSha256"]) as z:
        need(set(z.namelist())=={x["file"] for x in p["files"]}|{"result.json"},"entries")
        for f in p["files"]:
            b=z.read(f["file"]);need(len(b)==f["bytes"] and sha(b)==f["sha256"],"file_hash")
            d=json.loads(gzip.decompress(b));need(set(d["countryComponents"])==set(f["countries"]),"scope");docs[f["file"]]=d
    return docs
def main(out):
    p=read(PLAN);base=read(ROOT/"migration/v9/g2-operator-country-expansion-request.json")
    rows=[];old=previous(p["previous"]);old2=archive(base["previousArtifact"])
    l=old2["Lidl"];pl=old["plenitude_multicountry.json.gz"]
    rows.append({"status":"previous_archives_verified","avia":"FR/CH unchanged"})
    for c,url in p["sources"].items():
        try:
            status,raw=fetch(url);need(status==200,"http_status");t=text_from_html(raw)
            ev={"url":url,"bodySha256":sha(raw.encode()),"observedAt":now_iso(),"httpStatus":status}
            if c=="IT":
                item=plenitude(t,pl["countryComponents"]["IT"]["official_energy_rates_candidate"])
                item["sourceEvidence"]=ev
                pl["countryComponents"]["IT"]={"official_pay_per_use_rules":item}
                pl["provenanceByCountry"]["IT"]={"official_pay_per_use_rules":ev}
            else:
                item=lidl(c,t);item["sourceEvidence"]=ev
                need(c not in l["countryComponents"],"duplicate_country")
                l["countryComponents"][c]={"official_tariff_rules_candidate":item}
                l["provenanceByCountry"][c]={"official_tariff_rules_candidate":ev}
            rows.append({"country":c,"status":"candidate_rules_verified","source":ev})
        except Exception as e:
            rows.append({"country":c,"status":"blocked","exceptionType":type(e).__name__,"reason":str(e) if isinstance(e,ValueError) else "source_or_validation_failure"})
    for name,d in [("lidl_multicountry.json.gz",l),("plenitude_multicountry.json.gz",pl)]:
        rows.append({"operator":d["operator"],"countries":sorted(d["countryComponents"]),**save(out,name,d)})
    result={"runId":int(os.environ["GITHUB_RUN_ID"]),"publication":False,"runtimeAdmission":False,"rows":rows}
    write(out/"result.json",result);print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);p=a.parse_args();p.out.mkdir(parents=True,exist_ok=True);main(p.out)
