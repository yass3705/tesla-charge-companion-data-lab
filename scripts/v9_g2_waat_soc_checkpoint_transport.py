#!/usr/bin/env python3
"""Synthetic WAAT/SOC cross-job transport qualification ONLY; not a live exporter."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from soc_exact_checkpoint import SocCheckpoint

ROOT = Path(__file__).resolve().parents[1]
BINDING = "a" * 64
FILES = ("waat.json", "soc.json")
PLAN = {"0:0":{"chargePoint":{"power":22,"plug":"T2"}},
        "0:1":{"chargePoint":{"power":50,"plug":"CCS"}}}
NODE = """
import {Checkpoint} from './scripts/waat_public_exact_checkpoint.mjs';
const [mode,file,expected] = process.argv.slice(1);
const plan=['fixture-1','fixture-2'];
const valid=(key,value)=>value?.id===key && Object.keys(value).length===1;
const require=(v)=>{if(!v)throw Error('fixture assertion');};
if(mode==='produce'){
 const cp=new Checkpoint(file,'a'.repeat(64),null,()=>1000);
 cp.phase('map',plan,valid).put(plan[0],{id:plan[0]});
 cp.halt(720);
}else{
 let blocked=false;
 try{new Checkpoint(file,'a'.repeat(64),expected,()=>1719);}catch(e){blocked=e.message.includes('cooldown');}
 require(blocked);
 const cp=new Checkpoint(file,'a'.repeat(64),expected,()=>1720);
 const phase=cp.phase('map',plan,valid);
 require(phase.get(plan[0])?.id===plan[0] && phase.get(plan[1])===null);
 phase.put(plan[1],{id:plan[1]});
 require(phase.get(plan[0])?.id===plan[0] && phase.get(plan[1])?.id===plan[1]);
}
"""
def require(ok, code):
    if not ok:
        raise ValueError(code)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def node(mode,p,expected=""):
    subprocess.run(["node","--input-type=module","-e",NODE,mode,str(p),expected],
                   cwd=ROOT,check=True,timeout=30)
def unit(key):
    return {"chargePoint":PLAN[key]["chargePoint"],"status":200,"directTariffs":[],"error":None}
def safety(p):
    subprocess.run([sys.executable,str(ROOT/"scripts/public_safety_check.py"),str(p)],
                   check=True,capture_output=True,timeout=60)
def manifest(a,bundle):
    return {"schemaVersion":1,"mode":"fixture","status":"checkpoint_only",
            "producer":{"runId":a.run_id,"attempt":a.attempt,"headSha":a.head},
            "sources":["FR:waat_monta_public","CH:easy_closeouts"],
            "files":{f:{"bytes":(bundle/f).stat().st_size,"sha256":sha(bundle/f)} for f in FILES},
            "promotionAllowed":False}
def envelope(bundle, expected_files):
    require(bundle.is_dir() and not bundle.is_symlink(),"bundle")
    require(set(p.name for p in bundle.iterdir())==set(expected_files),"file_set")
    require(all(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<20000 for p in bundle.iterdir()),"file_envelope")
def produce(a):
    a.bundle.mkdir(parents=True,exist_ok=False)
    node("produce",a.bundle/"waat.json")
    cp=SocCheckpoint(a.bundle/"soc.json",BINDING,PLAN,clock=lambda:1000)
    cp.put("0:0",unit("0:0"));cp.halt(720)
    envelope(a.bundle,FILES)
    (a.bundle/"manifest.json").write_text(json.dumps(manifest(a,a.bundle),sort_keys=True,indent=2)+"\n")
    safety(a.bundle)
    print(sha(a.bundle/"manifest.json"))
def consume(a):
    envelope(a.bundle,(*FILES,"manifest.json"))
    require(re.fullmatch(r"[a-f0-9]{64}",a.manifest_sha or "") and sha(a.bundle/"manifest.json")==a.manifest_sha,"manifest_digest")
    require(json.loads((a.bundle/"manifest.json").read_bytes())==manifest(a,a.bundle),"manifest_identity")
    safety(a.bundle)
    work=a.bundle.parent/"waat-soc-restored"
    work.mkdir(exist_ok=False)
    hashes={}
    for f in FILES:
        target=work/f
        with target.open("xb") as stream:
            stream.write((a.bundle/f).read_bytes())
        hashes[f]=sha(target)
        require(hashes[f]==sha(a.bundle/f),"restore_digest")
    node("consume",work/"waat.json",hashes["waat.json"])
    try:
        SocCheckpoint(work/"soc.json",BINDING,PLAN,hashes["soc.json"],clock=lambda:1719)
    except ValueError as exc:
        require("cooldown" in str(exc),"soc_cooldown")
    else:
        raise ValueError("soc_cooldown_missing")
    cp=SocCheckpoint(work/"soc.json",BINDING,PLAN,hashes["soc.json"],clock=lambda:1720)
    require(cp.get("0:0")==unit("0:0") and cp.get("0:1") is None,"soc_exact_resume")
    cp.put("0:1",unit("0:1"))
    require(cp.get("0:0")==unit("0:0") and cp.get("0:1")==unit("0:1"),"soc_complete")
    report={"schemaVersion":1,"mode":"fixture","status":"PASS","runId":a.run_id,
            "headSha":a.head,"manifestSha256":a.manifest_sha,"restoredDigests":hashes,
            "sources":[{"source":s,"previousSuccesses":1,"missingUnitsProcessed":1,
                        "replayedSuccesses":0,"cooldownEnforced":True}
                       for s in ("FR:waat_monta_public","CH:easy_closeouts")],
            "networkIsolated":True,"supplierCalls":0,"publication":False,"liveExportQualified":False}
    a.report.parent.mkdir(parents=True,exist_ok=False)
    a.report.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    safety(a.report.parent)
    print(json.dumps(report))
def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("produce","consume"))
    p.add_argument("--bundle",type=Path,required=True)
    p.add_argument("--run-id",type=int,required=True)
    p.add_argument("--attempt",type=int,required=True)
    p.add_argument("--head",required=True)
    p.add_argument("--host-netns",required=True)
    p.add_argument("--manifest-sha")
    p.add_argument("--report",type=Path)
    a=p.parse_args()
    require(os.readlink("/proc/self/ns/net")!=a.host_netns,"network_namespace")
    require(all(row.split()[0]=="lo" for row in Path("/proc/net/route").read_text().splitlines()[1:] if row.strip()),"network_routes")
    require(a.run_id>0 and a.attempt>0 and re.fullmatch(r"[a-f0-9]{40}",a.head),"producer")
    request=json.loads((ROOT/"migration/v9/g2-waat-soc-transport-request.json").read_text())
    require(request=={"schemaVersion":1,"mode":"fixture_only","previousRun":46263108357,"technicalVerified":124,"blocking":9},"request")
    if a.action=="produce":
        produce(a)
    else:
        require(a.report is not None,"report")
        consume(a)
if __name__=="__main__":
    main()
