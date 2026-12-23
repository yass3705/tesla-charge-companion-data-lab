#!/usr/bin/env python3
"""Source-specific renewal entrypoints; derived Mobive makes no supplier call."""
import argparse,json,os,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import gh,REPO_ID,write
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_fixed_core_scheduled import latest,restore,identity
from scripts.v9_verified_renewal_inputs import require,verified_state,seal
from v9_rebuild.orchestrator import read_sources,artifact_digest
from v9_rebuild import belib,france_fixed_watch,operator_evidence
S={s["id"]:s for s in read_sources()}
BELIB="FR:belib";WATCH="FR:fixed_tariff_watch";MOBIVE="FR:mobive"
def mobive_from_watch(parent,out):
    require(not out.exists(),"new_derived_output")
    state=verified_state(parent,S[WATCH])
    before=artifact_digest(state)
    france_fixed_watch.validate_output(state,{p:state/p for p in france_fixed_watch.DATA})
    name=S[MOBIVE]["output_file"]
    path=state/"data/operator_direct"/name
    doc=operator_evidence.validate(path,ROOT/S[MOBIVE]["manifest"])
    require(doc.get("refresh",{}).get("lastResult")=="unchanged","mobive_watch_not_unchanged")
    require(doc.get("refresh",{}).get("semanticTariffContextSha256"),"mobive_watch_context")
    out.mkdir(parents=True);stage=out/"staged";stage.mkdir()
    shutil.copy2(path,stage/name)
    manifest=json.loads((ROOT/S[MOBIVE]["manifest"]).read_bytes())
    summary=["# Mobive official check via verified fixed tariff watch","",*("- "+line for line in manifest.get("summaryLines",[])),"- Fingerprint: "+doc["sourceEvidence"]["relevantTariffFingerprintSha256"],"- Evidence and refresh timestamps preserved; FAQ was not newly fetched by this projection."]
    (stage/"SUMMARY.md").write_text("\n".join(summary)+"\n")
    operator_evidence.validate(stage/name,ROOT/S[MOBIVE]["manifest"])
    require(artifact_digest(state)==before,"watch_parent_modified")
    row=seal(out,S[MOBIVE],stage,parent_sha=before[0])
    return {"source":MOBIVE,"status":"ok","artifactSetSha256":row["artifact_set_sha256"],"parentSetSha256":before[0],"byteIdentical":True,"freshAcquisition":False}
def bootstrap_belib(out):
    require(not out.exists(),"new_parent_required")
    out.mkdir();stage=out/"staged";stage.mkdir()
    r=restore_receipt(S[BELIB]["evidence"],stage)
    j=gh("actions/jobs/"+str(r["jobId"]))
    require(r["sourceId"]==BELIB and r["technicalValidation"]=="PASS" and j["run_id"]==r["runId"] and j["head_sha"]==r["runHeadSha"] and j["conclusion"]=="success","belib_source_job")
    belib.validate_output(stage)
    require(artifact_digest(stage)[0]==r["artifactSetSha256"],"belib_bootstrap_set")
    seal(out,S[BELIB],stage,parent_sha=None)
    return {"mode":"signed_initial","artifactId":r["artifactId"],"runId":r["runId"],"artifactSetSha256":r["artifactSetSha256"]}
def belib_advance(out,parent,*,runner=subprocess.run,static_input=None):
    require(not out.exists(),"new_generation_required")
    state=verified_state(parent,S[BELIB]);old=artifact_digest(state)
    belib.validate_output(state)
    out.mkdir(parents=True);stage=out/"staged"
    belib.run(stage,source=state,static_input=static_input,runner=runner)
    belib.validate_output(stage)
    require(artifact_digest(state)==old,"belib_parent_modified")
    row=seal(out,S[BELIB],stage,parent_sha=old[0])
    return {"source":BELIB,"status":"ok","parentSetSha256":old[0],"artifactSetSha256":row["artifact_set_sha256"]}
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",choices=(BELIB,MOBIVE),required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--parent",type=Path);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule","scheduled_main_only")
    require(not a.out.exists() and a.out.resolve()!=ROOT and ROOT not in a.out.resolve().parents,"new_workdir")
    if a.source==MOBIVE:
        require(a.parent is not None,"watch_parent_required")
        print(json.dumps(mobive_from_watch(a.parent,a.out)));return
    require(a.parent is None,"belib_parent_selected_internally")
    current=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    require(current["head_sha"]==os.environ["GITHUB_SHA"] and identity(current),"current_run_provenance")
    a.out.mkdir();parent=a.out/"parent";collection=a.out/"collection"
    prior=latest(current,BELIB)
    proof=restore(prior,parent,S[BELIB]) if prior else bootstrap_belib(parent)
    os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
    try:
        result=belib_advance(collection,parent)
    except (RuntimeError,ValueError,OSError):
        # A failed later HTML/inventory read must not erase the already valid
        # independent public charging and booking PDF observations.
        scope=collection/"staged/out/belib/pdf-scoped"
        if (scope/"receipt.json").is_file():
            write(scope/"provenance.json",{"source":BELIB,"runId":current["id"],"head":current["head_sha"],"parent":proof,"publication":False})
            diagnostic=collection/"staged/reports/belib/latest_diagnostic.json"
            if diagnostic.is_file():shutil.copy2(diagnostic,scope/"diagnostic.json")
        raise
    write(a.out/"renewal-proof.json",{"parent":proof,"result":result,"publication":False})
    print(json.dumps(result))
if __name__=="__main__":main()
