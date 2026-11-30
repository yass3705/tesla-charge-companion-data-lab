#!/usr/bin/env python3
"""Independent EBS extension after the already admitted four-route eCarUp generation."""
import argparse,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_ebs_shared_input import derive
from scripts.v9_verified_renewal_inputs import require,seal,verified_state
from scripts.v9_global_closure import sha,write
from scripts.v9_residual_renewals import S
from scripts.v9_ecarup_live_chain import RAW
from v9_rebuild.orchestrator import artifact_digest
SID="CH:ebs_ecarup";OWNER="CH:ecarup_owner"
def advance(parent,out):
    require(not out.exists(),"new_ebs_generation")
    proof=json.loads((parent/"proof.json").read_bytes())
    require(proof["status"]=="complete" and proof["publication"] is False,"ecarup_complete_required")
    o=verified_state(parent/"result/collections/CH_ecarup_owner",S[OWNER])
    before=artifact_digest(o)
    pin=parent/"national/national.json";raw=o/RAW
    d=proof["nationalSha256"]
    require(before[0]==proof["rows"][OWNER]["artifactSetSha256"] and sha(raw.read_bytes())==proof["rawSha256"] and sha(pin.read_bytes())==d,"ebs_same_generation")
    out.mkdir();stage=out/"collection/staged"
    q=derive(stage,pin,d,raw)
    require(q["status"]=="shared_input_candidate_pass" and artifact_digest(o)==before,"ebs_derivation")
    row=seal(out/"collection",S[SID],stage,parent_sha=before[0])
    verified_state(out/"collection",S[SID])
    q.update(status="complete",artifactSetSha256=row["artifact_set_sha256"],parentSetSha256=before[0],publication=False)
    write(out/"proof.json",q);return q
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--parent",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule","scheduled_main_only")
    advance(a.parent,a.out)
