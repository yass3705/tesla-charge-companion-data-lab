#!/usr/bin/env python3
"""Offline compatibility projection from the exact previously qualified Atlante artifact.
No supplier requests, credentials, bootstrap, or fresh acquisition claim.
"""
import argparse, gzip, hashlib, json, os, shutil, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh, pages, check_zip, safe_path, sha, write, REPO_ID
from v9_rebuild.orchestrator import artifact_digest, read_sources, validate_isolated_script_output
from scripts.atlante_station_tariffs import normalize_location, make_payload
from scripts.v9_g2_final_nine_followup import scan_candidate
REQUEST=ROOT/"migration/v9/g2-atlante-offline-projection-request.json"
RECEIPT=ROOT/"docs/v9-rebuild/evidence/emsp-restoration-20261105/atlante-handoff.json"
OUTPUT=Path("data/national/atlante_direct_stations_france.json.gz")
SRC="FR:atlante_direct"

def need(condition,rule):
    if not condition:raise ValueError(rule)

def load():
    p=json.loads(REQUEST.read_bytes());r=json.loads(RECEIPT.read_bytes())
    need(p["sourceId"]==SRC and p["dependencySourceId"]==r["sourceId"] and r["technicalValidation"]=="PASS" and p["allowProviderRequests"] is False and p["publication"] is False,"request_scope")
    for a,b in (("runId","runId"),("jobId","jobId"),("headSha","runHeadSha"),("artifactId","artifactId"),("zipSha256","artifactZipSha256"),("artifactSetSha256","artifactSetSha256")):
        need(p[a]==r[b],"receipt_binding")
    need(p["fileCount"]==len(r["files"]),"receipt_count")
    return p,r

def download(path):
    p,r=load()
    run=gh(f"actions/runs/{p['runId']}")
    need(run["head_sha"]==p["headSha"] and run["head_branch"]==r["runBranch"] and run["workflow_id"]==p["workflowId"] and run["repository"]["id"]==REPO_ID and run["status"]=="completed" and run["conclusion"]=="success","run_origin")
    jobs=pages(f"actions/runs/{p['runId']}/jobs","jobs")
    need(sum(j["id"]==p["jobId"] and j["conclusion"]=="success" for j in jobs)==1,"job_origin")
    arts=pages(f"actions/runs/{p['runId']}/artifacts","artifacts")
    a=next(x for x in arts if x["id"]==p["artifactId"])
    need(not a["expired"] and a["digest"]=="sha256:"+p["zipSha256"] and a["size_in_bytes"]==p["zipBytes"] and a["workflow_run"]["head_sha"]==p["headSha"] and a["workflow_run"]["id"]==p["runId"] and a["workflow_run"]["repository_id"]==REPO_ID,"artifact_origin")
    raw=gh(f"actions/artifacts/{p['artifactId']}/zip",binary=True)
    need(len(raw)==p["zipBytes"] and sha(raw)==p["zipSha256"],"download_integrity")
    path.write_bytes(raw)

def projection(map_doc,tiles,details,tariffs,reference,report):
    def keyed(rows):
        out={}
        for x in rows:
            k=x.get("id")
            need(k and k not in out and x.get("countryCode")=="FR" and x.get("partyId")=="ATL","station_identity")
            out[k]=x
        return out
    summaries=keyed(map_doc["locations"])
    tile_ids=set()
    for tile in tiles:tile_ids.update(keyed(tile["locations"]))
    expected=keyed(reference["locations"])
    need(set(summaries)==tile_ids==set(details)==set(tariffs)==set(expected),"inventory_identity")
    need(reference["metadata"]==report and not report["errors"] and report["country"]=="FR" and report["cpo"]=="FRATL" and report["inventoryStations"]==report["extractedStations"]==len(summaries) and report["tileAddedStations"]==0 and report["unmatchedTariffs"]==0 and report["unpricedConnectors"]==0,"reference_scope")
    rows=[]
    seen=set()
    for k,s in summaries.items():
        d=details[k];t=tariffs[k]
        row=normalize_location(s,d,t)
        need(row is not None and row["id"]==k and row["unpricedConnectorCount"]==0,"historical_normalizer")
        old=expected[k]
        for field in ("id","locationId","countryCode","partyId","address","city"):
            need(row[field]==old[field],"station_field_mismatch:"+field)
        # Historical legacy projection trims these two display fields.
        # Only surrounding whitespace may differ; identifiers and prices remain exact.
        for field in ("name","postalCode"):
            need(isinstance(old[field],str) and row[field]==old[field].strip(),"station_field_mismatch:"+field)
        need(row["openTwentyFourSeven"]==bool(old["locationOpenTwentyFourSeven"]),"station_hours")
        before={(c["evseId"],c["connectorId"]):c for c in old["connectors"]}
        after={(c["evseId"],c["connectorId"]):c for c in row["connectors"]}
        need(len(before)==len(old["connectors"]) and len(after)==len(row["connectors"]) and set(before)==set(after) and not seen.intersection(after),"connector_identity")
        seen.update(after)
        for key,c in after.items():
            b=before[key]
            need(c["pricePerKwhEur"]==b["pricePerKwhEur"] and c["powerKw"]==b["powerKw"] and c["connectorType"]==b["connectorType"] and c["kind"]==("DC" if b["powerType"].upper()=="DC" else "AC") and c["status"]==b["status"] and c["statusLastUpdated"]==b["statusLastUpdated"],"connector_semantics")
        rows.append(row)
    data=make_payload(map_doc,rows)
    need(len(seen)==report["pricedConnectors"]==report["connectorCount"]==data["counts"]["franceConnectorCount"] and data["counts"]["priceCounts"]==report["priceCounts"],"accounting")
    data["generatedAt"]=report["completedAt"]
    return data

def build(path,out):
    p,r=load();raw=path.read_bytes()
    with check_zip(raw,p["zipSha256"]) as z:
        mb=z.read("manifest.json")
        need(sha(mb)==p["manifestSha256"],"manifest_hash")
        m=json.loads(mb)
        rows=[x for x in m["sources"] if x.get("source")==p["dependencySourceId"] and x.get("module")=="atlante_fr_it" and x.get("status")=="ok"]
        need(m["status"]=="complete" and len(rows)==1 and rows[0]["files"]==r["files"] and rows[0]["artifact_set_sha256"]==p["artifactSetSha256"],"manifest_receipt")
        prefix="objects/FR_atlante_fr_it/"+p["artifactSetSha256"]+"/"
        need(set(z.namelist())=={"manifest.json"}|{prefix+f["path"] for f in r["files"]},"zip_entries")
        set_hash=hashlib.sha256()
        for f in sorted(r["files"],key=lambda x:x["path"]):
            safe_path(f["path"]);b=z.read(prefix+f["path"])
            need(len(b)==f["bytes"] and sha(b)==f["sha256"],"file_hash")
            set_hash.update(f["path"].encode()+b"\0"+f["sha256"].encode()+b"\n")
        need(set_hash.hexdigest()==p["artifactSetSha256"],"set_hash")
        base=prefix+"results/atlante-live/FR/"
        def get(name):return json.loads(z.read(base+name))
        reference=get("stations.json");report=get("report.json")
        need(reference==json.loads(gzip.decompress(z.read(prefix+"data/national/atlante_direct_stations_france_latest.json.gz"))),"reference_gzip")
        maps=get("raw/map-national.json")
        tiles=[get(f"raw/map-{i}.json") for i in range(4)]
        details={Path(n).stem:json.loads(z.read(n)) for n in z.namelist() if n.startswith(base+"raw/details/")}
        tariffs={Path(n).stem:json.loads(z.read(n)) for n in z.namelist() if n.startswith(base+"raw/tariffs/")}
        data=projection(maps,tiles,details,tariffs,reference,report)
    provenance={"acquisitionKind":p["acquisitionKind"],"sourceId":p["dependencySourceId"],"runId":p["runId"],"artifactId":p["artifactId"],"zipSha256":p["zipSha256"],"artifactSetSha256":p["artifactSetSha256"],"snapshotCompletedAt":report["completedAt"],"supplierCalls":0,"freshAcquisition":False}
    data["provenance"]=provenance
    with tempfile.TemporaryDirectory() as tmp:
        stage=Path(tmp)/"stage";output=stage/OUTPUT;output.parent.mkdir(parents=True)
        output.write_bytes(gzip.compress((json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode(),compresslevel=9,mtime=0))
        spec=next(s for s in read_sources() if s["id"]==SRC)
        need(spec["github_handoff"]=="unverified" and validate_isolated_script_output(spec,output),"output_contract")
        digest,files=artifact_digest(stage)
        dest=out/"candidate"/"objects"/"FR_atlante_direct"/digest
        dest.parent.mkdir(parents=True,exist_ok=True);shutil.copytree(stage,dest)
        row={"source":SRC,"module":"isolated_script","status":"ok","attempts":0,"manifest_sha256":spec["manifest_sha256"],"artifact":str((dest/OUTPUT).relative_to(out/"candidate")),"sha256":sha(output.read_bytes()),"artifact_set_sha256":digest,"files":files,"acquisitionKind":p["acquisitionKind"],"provenance":provenance}
        write(out/"candidate"/"manifest.json",{"schema_version":1,"status":"complete","sources":[row]})
        scan_candidate(out/"candidate")
    result={"sourceId":SRC,"status":"derived_candidate_pending_independent_review","provenance":provenance,"counts":data["counts"],"fileCount":len(files),"artifactSetSha256":digest,"publication":False,"liveRenewalQualified":False}
    write(out/"result.json",result);print(json.dumps(result))

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("mode",choices=["download","project"]);ap.add_argument("--zip",type=Path,required=True);ap.add_argument("--out",type=Path)
    args=ap.parse_args()
    if args.mode=="download":download(args.zip)
    else:
        need(args.out is not None,"out_required")
        build(args.zip,args.out)
