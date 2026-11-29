#!/usr/bin/env python3
"""Read-only derived Atlante FR artifact from a complete, locally verified FR/IT bundle."""
import argparse,gzip,json,os,shutil,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import sha,safe_path,write
from scripts.v9_g2_atlante_offline_projection import projection
from v9_rebuild.orchestrator import artifact_digest,read_sources,validate_isolated_script_output
from v9_rebuild.atlante_fr_it import validate_output
PARENT="FR:atlante_fr_it"
CHILD="FR:atlante_direct"
OUTPUT=Path("data/national/atlante_direct_stations_france.json.gz")
def need(ok,reason):
    if not ok:raise ValueError(reason)
def read(p):return json.loads(p.read_bytes())
def project_bundle(bundle,out,run_id):
    bundle=bundle.resolve();out=out.resolve()
    need(bundle!=ROOT and ROOT not in bundle.parents and out!=ROOT and ROOT not in out.parents and not out.exists() and bundle not in out.parents,"isolated_paths")
    m=read(bundle/"manifest.json")
    rows=[r for r in m["sources"] if r.get("source")==PARENT and r.get("module")=="atlante_fr_it" and r.get("status")=="ok"]
    need(m["schema_version"]==1 and m["status"]=="complete" and len(rows)==1,"parent_manifest")
    r=rows[0];rel=safe_path(r["artifact"]);need(rel.parts[:2]==("objects","FR_atlante_fr_it") and len(rel.parts)>3,"parent_object")
    state=bundle/Path(*rel.parts[:3]);primary=bundle/rel
    need(state.resolve().is_relative_to(bundle) and primary.resolve().is_relative_to(state) and not any(p.is_symlink() for p in state.rglob("*")),"parent_paths")
    digest,files=artifact_digest(state)
    need(digest==r["artifact_set_sha256"]==rel.parts[2] and files==r["files"] and sha(primary.read_bytes())==r["sha256"],"parent_integrity")
    reports=validate_output(state)
    base=state/"results/atlante-live/FR";raw=base/"raw"
    data=projection(read(raw/"map-national.json"),[read(p) for p in sorted(raw.glob("map-[0-9]*.json"))],{p.stem:read(p) for p in (raw/"details").glob("*.json")},{p.stem:read(p) for p in (raw/"tariffs").glob("*.json")},read(base/"stations.json"),reports["FR"])
    data["provenance"]={"acquisitionKind":"derived_from_validated_parent_bundle","sourceId":PARENT,"parentRun":run_id,"parentArtifactSetSha256":digest,"parentManifestSha256":sha((bundle/"manifest.json").read_bytes()),"snapshotCompletedAt":reports["FR"]["completedAt"],"supplierCalls":0,"freshAcquisition":False}
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage=Path(tmp)/"stage";f=stage/OUTPUT;f.parent.mkdir(parents=True)
        f.write_bytes(gzip.compress((json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode(),mtime=0))
        spec=next(s for s in read_sources() if s["id"]==CHILD)
        need(validate_isolated_script_output(spec,f),"child_contract")
        d,fs=artifact_digest(stage);dest=out/"objects/FR_atlante_direct"/d
        dest.parent.mkdir(parents=True);shutil.copytree(stage,dest)
        result={"source":CHILD,"module":"isolated_script","status":"ok","attempts":0,"manifest_sha256":spec["manifest_sha256"],"artifact":str((dest/OUTPUT).relative_to(out)),"sha256":sha(f.read_bytes()),"artifact_set_sha256":d,"files":fs,"acquisitionKind":"derived_from_validated_parent_bundle","provenance":data["provenance"]}
        write(out/"manifest.json",{"schema_version":1,"status":"complete","sources":[result]})
    return {"status":"projection_pass","source":CHILD,"parent":PARENT,"parentRun":run_id,"counts":data["counts"],"originalCollectionAt":reports["FR"]["completedAt"],"derivedArtifactSetSha256":d,"supplierCalls":0,"liveRenewalQualified":False,"publication":False}
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--parent",type=Path,required=True);ap.add_argument("--out",type=Path,required=True);ap.add_argument("--parent-run",type=int,required=True);a=ap.parse_args()
    try:print(json.dumps(project_bundle(a.parent,a.out,a.parent_run),ensure_ascii=False))
    except Exception:
        if a.out.exists() and a.out.resolve()!=ROOT and ROOT not in a.out.resolve().parents:
            # Do not delete caller-owned paths; only a newly created incomplete output is handled by the workflow.
            pass
        raise
