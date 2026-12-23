#!/usr/bin/env python3
"""Replay the exact two retained public PDF cell maps, no provider requests."""
import argparse,hashlib,io,json,stat,zipfile
from pathlib import Path
from scripts.v9_global_closure import gh,REPO_ID
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_verified_renewal_inputs import require
from scripts import belib_pdf_cells as cells
RUN=51356411496;HEAD="5802182b8df10112380b525b5c4dd5ee94e69ac4"
ART=17672074006;ZIP="ea8e556d1998a89a87bf536aa22254f9e6a6cdbac19c90b2856fe370887072d7";SIZE=14422
URLS={"charging":"https://belib.paris/assets/pdf/belib-charging-tariffs-fr-en.pdf",
      "booking":"https://belib.paris/assets/pdf/belib-booking-tariffs-fr-en.pdf"}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def replay(out,get=gh):
    run=get(f"actions/runs/{RUN}")
    require((run["workflow_id"],run["head_sha"],run["head_branch"],run["run_attempt"],run["event"],run["status"],run["conclusion"],run["repository"]["id"])==
            (465557457,HEAD,"main",1,"workflow_dispatch","completed","failure",REPO_ID),"pdf_native_run")
    jobs=all_items(get,f"actions/runs/{RUN}/jobs?per_page=100","jobs")
    require(len(jobs)==1 and (jobs[0]["id"],jobs[0]["name"],jobs[0]["run_id"],jobs[0]["head_sha"],jobs[0]["conclusion"])==
        (158665047498,"collect-belib-pdf",RUN,HEAD,"failure"),"pdf_native_job")
    for step in ("Verify the scoped receipt and public table evidence","Retain scoped PDF evidence even if cells require review"):
        matches=[s for s in jobs[0]["steps"] if s["name"]==step]
        require(len(matches)==1 and matches[0]["status"]=="completed" and matches[0]["conclusion"]=="success","pdf_retained_evidence_step")
    a=all_items(get,f"actions/runs/{RUN}/artifacts?per_page=100","artifacts")
    require(len(a)==1,"pdf_archive_count");a=a[0];o=a["workflow_run"]
    require((a["id"],a["name"],a["digest"],a["size_in_bytes"],a["expired"],o["id"],o["head_sha"],o["head_branch"],o["repository_id"])==
        (ART,"tcc-v9-belib-pdf-scoped-proof","sha256:"+ZIP,SIZE,False,RUN,HEAD,"main",REPO_ID),"pdf_archive_identity")
    raw=get(f"actions/artifacts/{ART}/zip",binary=True)
    require(len(raw)==SIZE and sha(raw)==ZIP,"pdf_zip_integrity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        require(len(names)==3 and set(names)=={"charging.bbox.xml","booking.bbox.xml","receipt.json"} and z.testzip() is None
            and not any(stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()),"pdf_zip_layout")
        p=json.loads(z.read("receipt.json"))
        require(p["source"]=="FR:belib_pdf_scoped" and p["runId"]==RUN and p["runHead"]==HEAD
            and p["status"]=="held" and p["stage"]=="table" and p["reason"]=="pdf_header_count"
            and p["providerCalls"]==2 and p["publication"] is False
            and p["scope"]=={"country":"FR","city":"Paris","operator":"Belib'","parkingIncluded":False,"htmlAndInventoryRefreshed":False}
            and p["prior"]["runId"]==47041317903 and p["prior"]["artifactId"]==15687438738,"pdf_prior_receipt")
        require(set(p["pdfs"])==set(URLS),"pdf_receipt_sources")
        observed={}
        for name,url in URLS.items():
            entry=p["pdfs"][name];data=z.read(name+".bbox.xml")
            require(entry["sourceUrl"]==url and entry["bboxSize"]==len(data) and entry["bboxSha256"]==sha(data),"pdf_bbox_integrity")
            observed[name]=data
        charging=cells.parse_charging(observed["charging"]);booking=cells.parse_booking(observed["booking"])
    p.update(status="verified_public_pdf_tariffs",charging=charging,booking=booking,
         qualifiedBy={"method":"offline_exact_retained_bbox_replay","sourceRunId":RUN,"sourceJobId":158665047498,
                      "sourceArtifactId":ART,"sourceZipSha256":ZIP,"providerCalls":0})
    p.pop("reason");p.pop("stage")
    require(not out.exists(),"pdf_new_qualification")
    out.mkdir(parents=True)
    (out/"receipt.json").write_text(json.dumps(p,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    for n,v in observed.items():(out/(n+".bbox.xml")).write_bytes(v)
    print(json.dumps({"status":p["status"],"qualifiedBy":p["qualifiedBy"],"charging":charging,"booking":booking}))
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path,required=True);a=parser.parse_args()
    replay(a.out)
if __name__=="__main__":main()
