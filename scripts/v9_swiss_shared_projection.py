#!/usr/bin/env python3
"""One national OICP generation; independently validate each Swiss projection."""
import argparse,hashlib,json,os,subprocess,sys,re,traceback
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.swiss_national_input import acquire,validate
from v9_rebuild.orchestrator import read_sources,run_batch,artifact_digest
from v9_rebuild.cwd_script import validate_output
from scripts.v9_verified_renewal_inputs import verified_state
ROUTES=["CH:ewd_official","CH:migrol_official","CH:autosense_amag","CH:partino_restricted","CH:tae_matterhorn","CH:fastned_official","CH:chevp_evpass","CH:shell_evpass","CH:saascharge_official","CH:ionity_national","CH:lidl_official","CH:plenitude_official"]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def write(p,v):
    p.write_text(json.dumps(v,indent=2,sort_keys=True)+"\n")
def project(out,national,expected,routes):
    out=out.resolve();national=national.resolve()
    if not routes or len(routes)!=len(set(routes)) or not set(routes)<=set(ROUTES):raise ValueError("reviewed_route_scope")
    if out.exists() or out==ROOT or ROOT in out.parents:raise ValueError("isolated_new_directory_required")
    raw=national.read_bytes()
    if sha(raw)!=expected:raise ValueError("national_pin")
    validate(raw);out.mkdir(parents=True)
    guard=out/"offline_guard";guard.mkdir()
    (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
    def no_network(command,**kwargs):
        env=dict(kwargs.pop("env",os.environ));env["PYTHONPATH"]=str(guard)+os.pathsep+env.get("PYTHONPATH","")
        env.pop("GH_TOKEN",None);env.pop("GITHUB_TOKEN",None)
        return subprocess.run(command,env=env,**kwargs)
    env=dict(os.environ,PYTHONPATH=str(guard)+os.pathsep+os.environ.get("PYTHONPATH",""))
    t=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
    if t.returncode==0 or "offline_network_forbidden" not in t.stderr:raise ValueError("network_guard")
    specs={s["id"]:s for s in read_sources()}
    rows={}
    with patch.dict(os.environ,TCC_CH_OICP_FILE=str(national),TCC_CH_OICP_SHA256=expected):
        for sid in routes:
            folder=out/sid.replace(":","_")
            stage="route_contract"
            try:
                spec=specs[sid]
                if spec["module"]!="cwd_script" or spec["secret_names"]:raise ValueError("projection_contract")
                stage="collector"
                manifest=run_batch([spec],folder,workers=1,attempts=1,runner=no_network)
                row=manifest["sources"][0]
                r={"status":row["status"],"reason":row.get("reason"),"nationalSha256":expected,"freshTariffProof":False}
                if row["status"]=="ok":
                    stage="projection_manifest"
                    state=verified_state(folder,spec)
                    stage="projection_validator"
                    validate_output(state,spec["method"])
                    digest,files=artifact_digest(state)
                    if digest!=row["artifact_set_sha256"]:raise ValueError("projection_digest")
                    r.update(artifactSetSha256=digest,files=files)
                rows[sid]=r
            except Exception as e:
                message=str(e)
                rows[sid]={"status":"failed","stage":stage,"exceptionType":type(e).__name__,"reasonCode":message if re.fullmatch(r"[a-z][a-z0-9_]{2,100}",message) else None,"trace":[{"file":Path(f.filename).name,"line":f.lineno,"function":f.name} for f in traceback.extract_tb(e.__traceback__)[-8:]],"nationalSha256":expected,"freshTariffProof":False}
            if sha(national.read_bytes())!=expected:raise ValueError("national_modified")
    result={"rows":rows,"nationalSha256":expected,"status":"complete" if all(x["status"]=="ok" for x in rows.values()) else "partial_failure","freshTariffProof":False,"scope":"national_projection_only"}
    write(out/"generation.json",result)
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--routes",nargs="+",required=True);a=p.parse_args()
    if os.environ.get("GITHUB_REF")!="refs/heads/main" or os.environ.get("GITHUB_EVENT_NAME")!="schedule":raise ValueError("scheduled_main_only")
    if a.out.exists():raise ValueError("new_generation_required")
    a.out.mkdir(parents=True)
    digest=acquire(a.out/"national")
    r=project(a.out/"projections",a.out/"national/national.json",digest,a.routes)
    return 0 if r["status"]=="complete" else 1
if __name__=="__main__":raise SystemExit(main())
