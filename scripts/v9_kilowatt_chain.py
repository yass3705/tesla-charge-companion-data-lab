#!/usr/bin/env python3
"""One Kilowatt acquisition, two isolated derived products from its exact package."""
import argparse,json,os,shutil,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from v9_rebuild.orchestrator import read_sources,run_batch,validated_dependency,artifact_digest
PARENT="MA:kilowatt_inventory"
CHILDREN=("MA:kilowatt_reconcile","MA:kilowatt_tariff_overlay")
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n")
def chain(out,replay=None,runner=None):
    out=out.resolve()
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError("isolated_new_directory_required")
    out.mkdir(parents=True)
    specs={x["id"]:x for x in read_sources()}
    parent=out/PARENT.replace(":","_")
    rows={}
    opts={"runner":runner} if runner else {}
    try:
        if replay:
            validated_dependency(replay,PARENT,"morocco_inventory")
            shutil.copytree(replay,parent)
        else:
            run_batch([specs[PARENT]],parent,workers=1,attempts=1,**opts)
        state=validated_dependency(parent,PARENT,"morocco_inventory")
        digest,files=artifact_digest(state)
        rows[PARENT]={"status":"ok","artifactSetSha256":digest,"mode":"archived_replay" if replay else "source_execution"}
    except Exception as e:
        rows[PARENT]={"status":"failed","exceptionType":type(e).__name__}
        for s in CHILDREN:rows[s]={"status":"blocked","reason":"validated_parent_unavailable"}
        report={"rows":rows,"status":"partial_failure","freshTariffProof":False}
        write(out/"chain-result.json",report);return report
    for s in CHILDREN:
        d=out/s.replace(":","_")
        dep=d/"input_dependencies"/PARENT.replace(":","_")
        try:
            shutil.copytree(parent,dep)
            m=run_batch([specs[s]],d,workers=1,attempts=1,**opts)
            row=m["sources"][0]
            if artifact_digest(state)!=(digest,files):raise ValueError("parent_changed")
            rows[s]={"status":row["status"],"parentArtifactSetSha256":digest,"artifactSetSha256":row.get("artifact_set_sha256"),"reason":row.get("reason"),"mode":"derived","freshTariffProof":False}
        except Exception as e:
            rows[s]={"status":"failed","exceptionType":type(e).__name__,"parentArtifactSetSha256":digest}
        finally:
            if dep.exists():shutil.rmtree(dep)
    result={"rows":rows,"status":"complete" if all(r["status"]=="ok" for r in rows.values()) else "partial_failure","freshTariffProof":False}
    write(out/"chain-result.json",result);return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--replay-parent",type=Path);a=p.parse_args()
    if a.replay_parent is None and (os.environ.get("GITHUB_REF")!="refs/heads/main" or os.environ.get("GITHUB_EVENT_NAME")!="schedule"):
        raise ValueError("scheduled_main_only")
    r=chain(a.out,a.replay_parent)
    print(json.dumps(r,sort_keys=True))
    return 0 if r["status"]=="complete" else 1
if __name__=="__main__":raise SystemExit(main())
