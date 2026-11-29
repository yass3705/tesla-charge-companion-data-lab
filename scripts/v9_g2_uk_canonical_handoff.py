#!/usr/bin/env python3
"""Package independently reviewed UK output in the canonical orchestrator envelope."""
import argparse,gzip,json,os,sys,stat,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,check_zip,sha,write,REPO_ID,safe_path
from scripts.v9_g2_operator_unification import need,read
from scripts.v9_g2_uk_chargy_closeout import download
from scripts.collect_uk_validated_open_feeds import summarize
from v9_rebuild.orchestrator import artifact_digest,read_sources
from v9_rebuild.uk_open_feeds import validate_output,OUTPUT,RAW,REPORT
PLAN=ROOT/"migration/v9/g2-uk-canonical-handoff-request.json"
def main(out):
    p=read(PLAN);e=read(ROOT/p["evidence"])
    need(p["sourceId"]==e["sourceId"]=="UK:validated_open_feeds" and p["sourceRun"]==e["runId"] and p["sourceArtifact"]==e["artifactId"] and e["technicalValidation"]=="PASS" and not p["publication"],"scope")
    run=gh("actions/runs/"+str(e["runId"]))
    need(run["head_sha"]==e["headSha"] and run["head_branch"]==e["runBranch"] and run["repository"]["id"]==REPO_ID and run["workflow_id"]==e["workflowId"] and run["status"]=="completed" and run["conclusion"]=="success","run_origin")
    j=gh("actions/jobs/"+str(e["jobId"]))
    need(j["run_id"]==e["runId"] and j["status"]=="completed" and j["conclusion"]=="success","job_origin")
    spec=next(s for s in read_sources() if s["id"]==p["sourceId"])
    need(spec["module"]=="uk_open_feeds" and spec["github_handoff"]=="unverified","registry_scope")
    prefix=Path("objects/UK_validated_open_feeds")/e["artifactSetSha256"]
    root=out/prefix
    need(not root.exists(),"existing_output")
    with check_zip(download(e),e["zipSha256"]) as z:
        need(set(z.namelist())=={"result.json"}|{"candidate/"+f["path"] for f in e["files"]},"entries")
        result=json.loads(z.read("result.json"))
        need(result["strictCompositeReady"] and not result["publication"] and result["runId"]==e["runId"] and result["composite"]["summary"]==e["summary"] and result["composite"]["files"]==e["files"],"result")
        for f in e["files"]:
            b=z.read("candidate/"+f["path"]);need(len(b)==f["bytes"] and sha(b)==f["sha256"],"file_hash")
            path=root/safe_path(f["path"]);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b)
    need(artifact_digest(root)==(e["artifactSetSha256"],e["files"]),"set_hash")
    d=validate_output(root);need(d==read(root/RAW) and d["summary"]==e["summary"],"raw_gzip_equivalence")
    impacted={}
    for s in d["sources"]:
        name=s["name"];need(bool(s.get("tccSourceRetrievedAt")),"source_stamp")
        keys=[];linked=set();affected=0
        tariff_ids={str(t["id"]) for t in s["tariffs"] if t.get("id") is not None}
        missing=set(s["summary"]["missingTariffIds"])
        for l in s["locations"]:
            for v in l.get("evses") or []:
                for c in v.get("connectors") or []:
                    keys.append((l.get("id"),v.get("evse_id") or v.get("uid") or v.get("id"),c.get("id")))
                    refs=set(map(str,c.get("tariff_ids") or []));linked.update(refs)
                    affected+=bool(refs&missing)
        need(all(all(k) for k in keys) and len(keys)==len(set(keys))==s["summary"]["connectors"] and linked-tariff_ids==missing,"connector_reference")
        if missing:impacted[name]={"missingTariffIds":len(missing),"connectorsReferencingMissingIds":affected}
        if name=="char.gy":
            for kind in ("locations","tariffs"):
                offset=0
                for page in [x for x in result["charGy"]["pages"] if x["kind"]==kind]:
                    batch=s[kind][offset:offset+page["count"]]
                    need(page["offset"]==offset and page["total"]==len(s[kind]) and sha(json.dumps(batch,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())==page["sha256"],"page_hash")
                    offset+=page["count"]
                need(offset==len(s[kind]),"page_accounting")
    need(impacted=={"char.gy":{"missingTariffIds":8,"connectorsReferencingMissingIds":1691},"ChargePlace Scotland":{"missingTariffIds":2,"connectorsReferencingMissingIds":116}},"missing_scope")
    row={"source":p["sourceId"],"module":spec["module"],"status":"ok","attempts":0,"artifact":str(prefix/OUTPUT),"sha256":next(f["sha256"] for f in e["files"] if f["path"]==str(OUTPUT)),"artifact_set_sha256":e["artifactSetSha256"],"files":e["files"],"acquisitionKind":"verified_multi_run_composite","provenance":{"sourceRun":e["runId"],"sourceArtifact":e["artifactId"],"sourceZipSha256":e["zipSha256"],"supplierCalls":0,"freshAcquisition":False}}
    manifest={"schema_version":1,"status":"complete","sources":[row]}
    write(out/"manifest.json",manifest)
    proof={"status":"PASS","sourceId":p["sourceId"],"runId":int(os.environ["GITHUB_RUN_ID"]),"sourceRun":e["runId"],"sourceArtifact":e["artifactId"],"artifactSetSha256":e["artifactSetSha256"],"manifestSha256":sha((out/"manifest.json").read_bytes()),"files":e["files"],"summary":e["summary"],"missingTariffScope":impacted,"supplierCalls":0,"publication":False,"freshAcquisition":False}
    print(json.dumps(proof))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);main(a.parse_args().out)
