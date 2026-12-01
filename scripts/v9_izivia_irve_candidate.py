#!/usr/bin/env python3
"""Official IZIVIA map method on explicitly verified national IRVE input, not a PAN archive fallback."""
import argparse,collections,gzip,json,math,os,re,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,sha
from scripts.v9_global_next_residual import signed
from scripts.v9_g2_final_six_batch import need
from scripts.v9_global_parent_chains import err
from v9_rebuild import france_irve as fr,izivia_fast as iz

def norm(v):return re.sub(r"[^A-Z0-9]","",str(v).upper())
def input_generation(root):
    irve=root/"irve";old=root/"old"
    a=signed("FR:irve_national",irve);b=signed("FR:izivia_fast",old)
    m=fr.validate_output(irve);iz.validate_output(old)
    hist=json.loads(gzip.decompress((old/iz.NATIONAL).read_bytes()))
    reference={norm(s["stationId"]):s for s in hist["stations"] if s.get("network")=="IZIVIA FAST"}
    national=json.loads(gzip.decompress((irve/fr.STATIC/"all.json.gz").read_bytes()))
    dyn=json.loads(gzip.decompress((irve/fr.DYNAMIC).read_bytes()))
    excluded={norm(r["id_pdc_itinerance"]) for r in dyn["records"]}
    by=collections.defaultdict(list)
    for r in national:
        sid=norm(r[0])
        if re.fullmatch(r"FRIZFPFAST\d+",sid):by[sid].append(r)
    need(len(by)==668 and len(reference)==620,"known_snapshot_scope")
    stations=[];ledger=[];counts=collections.Counter()
    for sid,rs in sorted(by.items()):
        state="candidate_new_requires_official_identity"
        if len(rs)!=1:state="ambiguous_station"
        else:
            r=rs[0];ids={norm(v) for g in r[8] for v in g[6]};active=sorted(ids-excluded)
            if r[5]!="IZIVIA":state="operator_mismatch"
            elif not all(type(v) in (float,int) and math.isfinite(v) for v in r[3:5]):state="invalid_coordinates"
            elif not active:state="no_remaining_supported_evse"
            elif sid in reference:
                if not ids & {norm(v) for v in reference[sid]["pdcIds"]}:state="historical_evse_mismatch"
                else:state="known_exact_station_evse"
            if state in ("known_exact_station_evse","candidate_new_requires_official_identity"):
                stations.append({"stationId":sid,"network":"IZIVIA FAST","name":r[1],"address":r[2],"lat":r[3],"lon":r[4],"pdcIds":active})
        counts[state]+=1;ledger.append({"stationId":sid,"state":state})
    need(sum(counts.values())==668 and len(stations)==counts["known_exact_station_evse"]+counts["candidate_new_requires_official_identity"],"input_scope")
    return {"stations":stations}, {"irveArtifactId":a["artifactId"],"irveSetSha256":a["artifactSetSha256"],"irveAllSha256":m["allSha256"],"panReferenceArtifactId":b["artifactId"],"panReferenceSetSha256":b["artifactSetSha256"],"inputCounts":dict(counts),"inputLedger":ledger,"freshNationalAcquisition":False}

def run(out,prepared=None):
    with tempfile.TemporaryDirectory() as t:
        temp=Path(t);root=temp/"signed";root.mkdir()
        doc,proof=input_generation(root) if prepared is None else prepared
        work=temp/"work";work.mkdir()
        p=work/iz.NATIONAL;p.parent.mkdir(parents=True)
        p.write_bytes(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(",",":")).encode(),mtime=0))
        digest=sha(p.read_bytes())
        # Use the exact historical official map collector and offer compiler; only the national input changes.
        for rel in (iz.CAPTURE_SCRIPT,iz.PROBE,iz.BUILD_SCRIPT):
            f=work/rel;f.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,f)
        env=dict(os.environ);env.pop("GH_TOKEN",None);env.pop("GITHUB_TOKEN",None)
        r=subprocess.run([sys.executable,str(work/iz.CAPTURE_SCRIPT)],cwd=work,env=env,capture_output=True,text=True,timeout=5400,check=False)
        if r.returncode:
            return dict(proof,status="official_capture_failed",returnCode=r.returncode,diagnosticTypes=sorted(set(re.findall(r"^([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)):",r.stderr,re.M))),publication=False,admitted=False)
        need(sha(p.read_bytes())==digest,"national_input_mutated")
        capture=json.loads(gzip.decompress((work/iz.TEMP_CAPTURE).read_bytes()))
        summary=capture["summary"]
        need(summary["network"]=="IZIVIA FAST" and len(capture["stations"])==len(doc["stations"]) and {s["stationId"] for s in capture["stations"]}=={s["stationId"] for s in doc["stations"]},"capture_scope")
        status=collections.Counter(r["status"] for r in capture["stations"])
        need(dict(status)==summary["statuses"],"capture_accounting")
        if summary["detailFailureCount"] or status["pricing_request_failed"]:
            return dict(proof,status="official_capture_incomplete",captureSummary={"statuses":dict(status),"detailFailureCount":summary["detailFailureCount"],"unresolvedDetailRequests":summary["unresolvedDetailRequests"]},publication=False,admitted=False)
        r=subprocess.run([sys.executable,str(work/iz.BUILD_SCRIPT),str(work/iz.TEMP_CAPTURE),str(work/iz.TEMP_OFFERS),"--inventory-output",str(work/iz.TEMP_INVENTORY)],cwd=work,env=env,capture_output=True,text=True,timeout=600,check=False)
        need(r.returncode==0,"official_compiler_failed")
        # Validate in the existing adapter's normal file layout, without changing its tariff checks.
        for a,b in ((iz.TEMP_CAPTURE,iz.CAPTURE),(iz.TEMP_SUMMARY,iz.SUMMARY),(iz.TEMP_OFFERS,iz.OFFERS),(iz.TEMP_INVENTORY,iz.INVENTORY)):
            f=work/b;f.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(work/a,f)
        offers=iz.validate_output(work)
        known={x["stationId"] for x in proof["inputLedger"] if x["state"]=="known_exact_station_evse"}
        candidate={x["stationId"] for x in proof["inputLedger"] if x["state"]=="candidate_new_requires_official_identity"}
        priced={s for o in offers["directOffers"] for s in o["stationIds"]}
        need(priced<=known|candidate,"offered_outside_input")
        # New IRVE stations remain review-only even when the map returns a price.
        # Keep the entire validated raw capture and compiler output as evidence, not publication.
        dest=out/"candidate";dest.mkdir()
        files={}
        for rel in (iz.NATIONAL,iz.CAPTURE,iz.SUMMARY,iz.OFFERS,iz.INVENTORY):
            f=dest/rel;f.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(work/rel,f)
            files[str(rel)]={"bytes":f.stat().st_size,"sha256":sha(f.read_bytes())}
        result=dict(proof,status="official_irve_bound_candidate_pass",inputSha256=digest,knownPricedStations=len(priced&known),newPricedCandidates=len(priced&candidate),newPricedIds=sorted(priced&candidate),captureStatuses=dict(status),newStationAdmission=0,allTariffAdmission=0,publication=False,admitted=False,files=files)
        write(dest/"manifest.json",result)
        return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    need(os.environ.get("GITHUB_REF")=="refs/heads/rebuild/v9-20261020" and os.environ.get("GITHUB_EVENT_NAME")=="push","review_branch_only")
    need(not a.out.exists(),"new_candidate_required");a.out.mkdir()
    try:proof=run(a.out)
    except Exception as e:proof={"status":"blocked",**err(e),"publication":False,"admitted":False}
    write(a.out/"proof.json",proof)
