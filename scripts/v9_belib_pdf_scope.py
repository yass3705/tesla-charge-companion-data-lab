#!/usr/bin/env python3
"""A narrowly scoped native correction of changed official Bélib tariff PDFs."""
import argparse,hashlib,json,os,subprocess,tempfile,urllib.request,urllib.error
from datetime import datetime,timezone
from pathlib import Path
from scripts import belib_pdf_cells as cells
from scripts import v9_fixed_core_scheduled as f
from scripts import v9_fixed_fr_recovery as r
from scripts.v9_global_closure import gh,REPO_ID
from scripts.v9_electroverse_cycle_history import all_items
from scripts.v9_verified_renewal_inputs import require,verified_state
from v9_rebuild.orchestrator import read_sources
PATH=".github/workflows/belib-pdf-reviewed-correction-20261223.yml"
TITLE="Belib official PDF reviewed correction 20261223"
URLS={"charging":"https://belib.paris/assets/pdf/belib-charging-tariffs-fr-en.pdf",
      "booking":"https://belib.paris/assets/pdf/belib-booking-tariffs-fr-en.pdf"}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def identity(run):
    return (run["head_branch"]=="main" and run["event"]=="workflow_dispatch" and run["path"]==PATH
            and run["display_title"]==TITLE and run["repository"]["id"]==REPO_ID and run["run_attempt"]==1
            and run["status"] in {"queued","in_progress"})
def unique(run,get):
    q=get(f"actions/workflows/{run['workflow_id']}/runs?branch=main&event=workflow_dispatch&per_page=100")
    require(q["total_count"]==len(q["workflow_runs"])==1 and q["workflow_runs"][0]["id"]==run["id"]
            and identity(q["workflow_runs"][0]),"belib_scope_already_attempted")
def prove_failed_recovery(get):
    previous=r.validate_failed(get);r.no_newer_fixed_schedule(previous,get)
    run=get("actions/runs/51352128081")
    require((run["workflow_id"],run["head_sha"],run["run_attempt"],run["status"],run["conclusion"],run["event"])==
       (465529243,"af4169c48709854dbb2656d8593bef71bdabfabb",1,"completed","failure","workflow_dispatch"),"belib_recovery_run")
    jobs=all_items(get,"actions/runs/51352128081/jobs?per_page=100","jobs")
    target=[j for j in jobs if j["name"]=="belib-last-good-renewal"]
    require(len(target)==1 and (target[0]["id"],target[0]["conclusion"])==(158650220633,"failure"),"belib_recovery_job")
    arts=all_items(get,"actions/runs/51352128081/artifacts?per_page=100","artifacts")
    require(not any(a["name"]==f.artifact_name("FR:belib") for a in arts),"belib_recovery_archive_exists")
    return previous
def fetch(url):
    # Existing public official PDF only. No cookie, credentials, retry, or
    # alternate route after refusal. A rate-limit stops the entire scope.
    req=urllib.request.Request(url,headers={"User-Agent":"TeslaChargeCompanion/9 tariff-source-check","Accept":"application/pdf"})
    with urllib.request.urlopen(req,timeout=45) as response:
        require(response.status==200 and response.geturl()==url,"belib_pdf_response_identity")
        raw=response.read(5*1024*1024+1)
    require(0<len(raw)<=5*1024*1024 and raw.startswith(b"%PDF-"),"belib_pdf_format")
    return raw
def bbox(raw):
    with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
        tmp.write(raw);tmp.flush()
        result=subprocess.run(["pdftotext","-bbox-layout",tmp.name,"-"],check=True,capture_output=True,timeout=30)
    require(0<len(result.stdout)<=3*1024*1024,"belib_bbox_bound")
    return result.stdout
def collect(run,out,*,get=gh,request=fetch,layout=bbox):
    require(identity(run),"belib_scope_current_run")
    unique(run,get);previous=prove_failed_recovery(get)
    spec=next(x for x in read_sources() if x["id"]=="FR:belib")
    require(not out.exists(),"belib_new_output")
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as td:
        prior=f.latest(previous,spec["id"],get);root=Path(td)/"parent"
        require(prior is not None and prior[0]["id"]==47041317903 and prior[2]["id"]==15687438738,"belib_exact_previous_valid")
        proof=f.restore(prior,root,spec,get)
        state=verified_state(root,spec)
        before=json.loads((state/"data/operator_direct/belib_official_paris.json").read_text())
        unique(run,get);r.no_newer_fixed_schedule(previous,get)
        os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
        receipt={"schemaVersion":1,"source":"FR:belib_pdf_scoped","status":"held","runId":run["id"],
            "runHead":run["head_sha"],"providerCalls":0,"prior":proof,"publication":False,
            "observedAt":datetime.now(timezone.utc).isoformat(),"pdfs":{},"scope":{"country":"FR","city":"Paris",
            "operator":"Belib'","parkingIncluded":False,"htmlAndInventoryRefreshed":False}}
        try:
            for name,url in URLS.items():
                receipt["stage"]=name
                receipt["providerCalls"]+=1
                raw=request(url);xml=layout(raw)
                p=out/(name+".bbox.xml");p.write_bytes(xml)
                receipt["pdfs"][name]={"sourceUrl":url,"pdfSha256":sha(raw),"pdfSize":len(raw),
                    "bboxSha256":sha(xml),"bboxSize":len(xml),"priorPdfSha256":before["sourceEvidence"][name+"PdfSha256"]}
            receipt["stage"]="table"
            charging=cells.parse_charging((out/"charging.bbox.xml").read_bytes())
            booking=cells.parse_booking((out/"booking.bbox.xml").read_bytes())
            receipt["charging"]=charging;receipt["booking"]=booking
            receipt["status"]="verified_public_pdf_tariffs"
            receipt.pop("stage")
        except urllib.error.HTTPError as error:
            receipt["reason"]="official_pdf_http_failure";receipt["httpStatus"]=error.code
        except ValueError as error:
            receipt["reason"]=str(error) if re_safe(str(error)) else "official_pdf_contract_failed"
        except (urllib.error.URLError,subprocess.SubprocessError,OSError):
            receipt["reason"]="official_pdf_transport_or_layout"
        (out/"receipt.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
        return receipt
def re_safe(value):
    import re
    return re.fullmatch(r"(?:pdf|belib)_[a-z0-9_]{1,90}",value) is not None
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    require(os.environ["GITHUB_REF"]=="refs/heads/main" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch"
        and os.environ["GITHUB_RUN_ATTEMPT"]=="1","belib_scope_context")
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    require(event.get("inputs",{}).get("failed_recovery")=="51352128081","belib_scope_review_input")
    run=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    require(run["head_sha"]==os.environ["GITHUB_SHA"],"belib_scope_current_head")
    receipt=collect(run,a.out)
    print(json.dumps({k:receipt[k] for k in ("status","providerCalls","publication")}))
    if receipt["status"]!="verified_public_pdf_tariffs":raise SystemExit(2)
if __name__=="__main__":main()
