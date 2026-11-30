#!/usr/bin/env python3
"""Exercise real parent-child contracts with retained, immutable parent artifacts."""
import collections,hashlib,json,os,re,stat,subprocess,sys,tempfile,traceback
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,gh,sha
from scripts.v9_g2_final_six_batch import archive,need
from v9_rebuild.orchestrator import read_sources,validated_dependency,artifact_digest,run_source,safe_relative
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"global-parent-chains.json").read_bytes())
registry={s["id"]:s for s in read_sources()}
def err(e):
    m=str(e)
    return {"exceptionType":type(e).__name__,"reasonCode":m if re.fullmatch(r"[a-z][a-z0-9_]{2,100}",m) else None,"trace":[{"file":Path(f.filename).name,"line":f.lineno,"function":f.name} for f in traceback.extract_tb(e.__traceback__)[-8:]]}
def restore_parent(sid,bundle):
    r=json.loads((ROOT/registry[sid]["evidence"]).read_bytes())
    need(r["sourceId"]==sid and r.get("technicalValidation","PASS")=="PASS","source_receipt")
    run=gh("actions/runs/"+str(r["runId"]))
    need(run["head_sha"]==r["runHeadSha"] and run["status"]=="completed" and run["repository"]["id"]==1339783323,"parent_run")
    if "jobId" in r:
        j=gh("actions/jobs/"+str(r["jobId"]))
        need(j["run_id"]==r["runId"] and j["head_sha"]==r["runHeadSha"] and j["conclusion"]=="success","parent_job")
    else:
        need(run["conclusion"]=="success","parent_run_conclusion")
    with archive(r["runId"],r["runHeadSha"],r["artifactId"],r["artifactZipSha256"],r.get("artifactZipBytes")) as z:
        names=z.namelist()
        need("manifest.json" in names and not any(stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()),"parent_zip_structure")
        m=json.loads(z.read("manifest.json"))
        need(m["status"]=="complete" and len(m["sources"])==1,"parent_manifest")
        row=m["sources"][0]
        need(row["source"]==sid and row["module"]==registry[sid]["module"] and row["status"]=="ok","parent_source")
        d=row["artifact_set_sha256"];need(re.fullmatch(r"[a-f0-9]{64}",d),"parent_digest")
        prefix="objects/"+sid.replace(":","_")+"/"+d+"/"
        fs=row["files"]
        need(set(names)=={"manifest.json"}|{prefix+f["path"] for f in fs},"parent_entries")
        if "files" in r:need(sorted(r["files"],key=lambda f:f["path"])==fs and r["artifactSetSha256"]==d,"receipt_files")
        for f in fs:
            b=z.read(prefix+f["path"]);need(len(b)==f["bytes"] and sha(b)==f["sha256"],"parent_file_hash")
        for name in names:
            target=bundle/safe_relative(name);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(name))
    state=validated_dependency(bundle,sid,registry[sid]["module"])
    need(artifact_digest(state)==(d,fs),"parent_set")
    return {"source":sid,"artifactId":r["artifactId"],"runId":r["runId"],"artifactSetSha256":d,"artifactZipSha256":r["artifactZipSha256"]},state
def no_network_runner(command,**kwargs):
    env=dict(kwargs.pop("env",os.environ));guard=Path(env["TCC_OFFLINE_GUARD"])
    env["PYTHONPATH"]=str(guard)+os.pathsep+env.get("PYTHONPATH","")
    return subprocess.run(command,env=env,**kwargs)
def chain(child,parent,root,guard):
    out=root/child.replace(":","_");out.mkdir()
    bundle=out/"input_dependencies"/parent.replace(":","_")
    receipt,state=restore_parent(parent,bundle)
    # Check missing and corrupted parents fail before any provider subprocess.
    missing=root/(child.replace(":","_")+"-missing");missing.mkdir()
    def forbidden(*a,**k):raise AssertionError("collector_invoked_with_invalid_parent")
    r=run_source(registry[child],missing,attempts=1,runner=forbidden)
    need(r["status"]=="failed" and r["reason"]=="validated_dependency_missing","missing_parent_gate")
    f=next(x for x in state.rglob("*") if x.is_file());raw=f.read_bytes()
    try:
        f.write_bytes(raw+b"tamper")
        r=run_source(registry[child],out,attempts=1,runner=forbidden)
        need(r["status"]=="failed" and r["reason"]=="validated_dependency_invalid","tampered_parent_gate")
    finally:f.write_bytes(raw)
    with patch.dict(os.environ,TCC_OFFLINE_GUARD=str(guard)):
        r=run_source(registry[child],out,attempts=1,runner=no_network_runner)
    if r["status"]!="ok":
        return {"status":"dependency_replay_blocked","parent":receipt,"missingParentRejected":True,"tamperedParentRejected":True,"collectorReason":r.get("reason"),"attempts":r.get("attempts"),"recurringParentRequired":True}
    state=out/Path(*safe_relative(r["artifact"]).parts[:3])
    need(artifact_digest(state)==(r["artifact_set_sha256"],r["files"]),"child_set")
    return {"status":"dependency_replay_pass","parent":receipt,"missingParentRejected":True,"tamperedParentRejected":True,"childArtifactSetSha256":r["artifact_set_sha256"],"childFiles":r["files"],"recurringParentRequired":True,"freshTariffProof":False}
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    a=p["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        previous=json.loads(z.read("implementation-results.json"))["rows"]
        need(len(previous)==len({r["source"] for r in previous})==74,"previous_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in previous),"individual_equality")
    rows={r["source"]:dict(r) for r in previous if r["source"] not in p["installedNow"]}
    need(len(rows)==72,"scope")
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"offline";guard.mkdir()
        # Block network in subprocesses including direct sockets. No credentials in this environment.
        (guard/"sitecustomize.py").write_text("import socket\n def placeholder(): pass\n".replace(" def placeholder(): pass\n","def denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n"))
        with patch.dict(os.environ,PYTHONPATH=str(guard)+os.pathsep+os.environ.get("PYTHONPATH","")):
            test=subprocess.run([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],capture_output=True,text=True)
            need(test.returncode!=0 and "offline_network_forbidden" in test.stderr,"network_gate")
        for child,parent in p["chains"].items():
            try:rows[child].update(chain(child,parent,root,guard))
            except Exception as e:rows[child].update(status="dependency_check_failed",**err(e),parentSource=parent)
    for sid,row in sorted(rows.items()):
        write(out/"individual"/(sid.replace(":","_")+".json"),row)
    result=list(rows.values())
    write(out/"chain-results.json",{"rows":result,"installed":63,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":72,"testedChains":len(p["chains"]),"outcomes":dict(collections.Counter(r["status"] for r in result)),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))
