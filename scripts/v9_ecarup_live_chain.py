#!/usr/bin/env python3
"""Fresh one-generation eCarUp chain; no archived data or unbounded retry."""
import argparse,collections,hashlib,http.client,json,math,os,re,shutil,subprocess,sys,time,urllib.error,urllib.parse,urllib.request
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.swiss_national_input import acquire,validate,operator_records
from scripts.v9_global_closure import write,sha
from scripts.v9_global_parent_chains import err
from scripts.v9_verified_renewal_inputs import require,seal
from v9_rebuild.orchestrator import read_sources,artifact_digest
from v9_rebuild import cwd_script
RAW=Path("data/switzerland/ecarup-public-stations.json")
URL="https://ecarup.com/api/stations"
GRID=[(45.75+i*.11,5.75+j*.16) for i in range(22) for j in range(33)]
S={s["id"]:s for s in read_sources()}
def fetch_rows(url,*,get=urllib.request.urlopen,sleep=time.sleep):
    """Retry transport truncation only; never retry HTTP status failures."""
    for attempt in range(3):
        try:
            with get(urllib.request.Request(url,headers={"User-Agent":"eCarUp/2.6.0 Android TCC-readonly","Accept":"application/json"}),timeout=35) as response:
                require(response.status==200,"ecarup_http_status")
                data=json.load(response)
            require(isinstance(data,list),"ecarup_response_schema")
            return data,attempt
        except urllib.error.HTTPError:
            raise
        except (http.client.IncompleteRead, http.client.RemoteDisconnected, TimeoutError, ConnectionResetError):
            if attempt==2:raise
            sleep((5,15)[attempt])
def collect_raw(path,*,grid=GRID,get=urllib.request.urlopen,sleep=time.sleep,diagnostic=None):
    require(not path.exists(),"new_raw_required")
    rows={};conflicts=set();attempted=0;retries=0
    for lat,lon in grid:
        q=urllib.parse.urlencode({"location":f"{lat:.5f},{lon:.5f}","includePartners":"true","onlyAvailable":"false"})
        attempted+=1
        if diagnostic is not None:diagnostic.update(gridIndex=attempted,completedGridUnits=attempted-1,transportRetries=retries)
        data,extra=fetch_rows(URL+"?"+q,get=get,sleep=sleep)
        retries+=extra
        if diagnostic is not None:diagnostic.update(completedGridUnits=attempted,transportRetries=retries)
        for s in data:
            require(isinstance(s,dict),"ecarup_station_schema")
            sid=s.get("ID");a=s.get("Latitude");b=s.get("Longitude")
            if not sid or type(a) not in (int,float) or type(b) not in (int,float) or not (45.7<=a<=48.1 and 5.7<=b<=10.8):continue
            # Retain exactly fields used by existing finalizers; never retain contact identifiers.
            row={k:s.get(k) for k in ("ID","Name","Address","Latitude","Longitude")}
            row["ContactDetails"]={"OperatorName":(s.get("ContactDetails") or {}).get("OperatorName")}
            row["Connectors"]=[{**{k:c.get(k) for k in ("Id","Name","AccessType","State","MaxPower","Price")},"Hubject":{"ID":(c.get("Hubject") or {}).get("ID")}} for c in (s.get("Connectors") or [])]
            # State can change within a grid collection. Conflicting identity or tariff cannot silently overwrite.
            def static(v):
                return {**v,"Connectors":sorted([{k:x for k,x in c.items() if k!="State"} for c in v["Connectors"]],key=lambda x:str(x["Id"]))}
            if sid in rows and static(rows[sid])!=static(row):conflicts.add(sid)
            rows[sid]=row
        sleep(1)
    # Quarantine conflicting station identities; no tariff from those stations is assigned.
    for sid in conflicts:rows.pop(sid,None)
    require(bool(rows) and attempted==len(grid),"ecarup_incomplete_grid")
    ops=collections.Counter((s["ContactDetails"].get("OperatorName") or "").strip() for s in rows.values())
    doc={"schemaVersion":1,"country":"CH","source":"eCarUp public Android-app API","endpoint":URL,"queryFormat":"location=lat,lng&includePartners=true&onlyAvailable=false","requestCount":attempted+retries,"gridUnits":attempted,"transportRetries":retries,"errorCount":0,"stationCount":len(rows),"operatorCount":len(ops),"operatorSummary":[{"operatorName":k,"stationCount":v} for k,v in ops.most_common()],"errors":[],"stations":list(rows.values()),"quarantinedConflictCount":len(conflicts),"retrievedAt":datetime.now(timezone.utc).isoformat()}
    path.parent.mkdir(parents=True,exist_ok=True);write(path,doc)
    return {"requests":attempted+retries,"gridUnits":attempted,"transportRetries":retries,"stations":len(rows),"quarantinedConflicts":len(conflicts),"rawSha256":sha(path.read_bytes())}
def run_chain(root,pin,d,raw,*,runner=subprocess.run):
    require(not root.exists(),"new_chain")
    require(sha(pin.read_bytes())==d,"national_pin");validate(pin.read_bytes())
    doc=json.loads(raw.read_bytes());require(doc["errorCount"]==0 and doc["stationCount"]==len(doc["stations"]) and bool(doc["stations"]),"raw_inventory_complete")
    root.mkdir();proofs={};digest=sha(raw.read_bytes())
    env={k:v for k,v in os.environ.items() if not re.search(r"TOKEN|SECRET|API_KEY|PASSWORD|PASS$|SUBSCRIPTION_KEY",k,re.I)}
    guard=root/"guard";guard.mkdir();(guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
    env.update(TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=d,PYTHONPATH=str(guard)+os.pathsep+str(ROOT)+os.pathsep+str(ROOT/"scripts"))
    probe=runner([sys.executable,"-c","import socket; socket.create_connection(('example.invalid',443))"],env=env,capture_output=True,text=True,timeout=10)
    require(probe.returncode!=0 and "offline_network_forbidden" in probe.stderr,"network_guard")
    owner=root/"owner";coord=root/"coordinate"
    for sid,name,out,prev in [("CH:ecarup_owner","swiss_ecarup_owner",owner,None),("CH:ecarup_coordinate","swiss_ecarup_coordinate",coord,owner),("CH:ewo_ecarup","swiss_ewo",root/"ewo",None)]:
        try:
            if prev:require(proofs["CH:ecarup_owner"]["status"]=="ok","owner_parent")
            out.mkdir();p=out/RAW;p.parent.mkdir(parents=True);shutil.copy2(raw,p);(out/"docs").mkdir()
            if prev:
                exact=Path(cwd_script.METHODS["swiss_ecarup_owner"][1]);shutil.copy2(prev/exact,out/exact)
            rr=runner([sys.executable,str(ROOT/cwd_script.METHODS[name][0])],cwd=out,env=env,capture_output=True,text=True,timeout=420)
            require(rr.returncode==0,"ecarup_rebuild_failed")
            code="import sys; from pathlib import Path; from v9_rebuild.cwd_script import validate_output; validate_output(Path(sys.argv[1]),sys.argv[2])"
            rr=runner([sys.executable,"-c",code,str(out),name],env=env,cwd=ROOT,capture_output=True,text=True,timeout=180)
            require(rr.returncode==0,"ecarup_validator_failed")
            require(sha(p.read_bytes())==digest and sha(pin.read_bytes())==d,"ecarup_parent_mutated")
            payload=json.loads((out/cwd_script.METHODS[name][1]).read_bytes())
            proofs[sid]={"status":"ok","rawSha256":digest,"nationalSha256":d,"artifactSetSha256":artifact_digest(out)[0],"counts":payload.get("counts"),"nationalEvseCount":payload.get("nationalEvseCount"),"pricedEvseCount":payload.get("pricedEvseCount")}
        except Exception as e:proofs[sid]={"status":"blocked",**err(e)}
    sid="CH:ecarup_finalization"
    try:
        require(proofs["CH:ecarup_coordinate"]["status"]=="ok","coordinate_parent_required")
        out=root/"final"
        code="import sys; from pathlib import Path; from v9_rebuild.swiss_ecarup_finalizer import run; run(Path(sys.argv[1]),Path(sys.argv[2]))"
        rr=runner([sys.executable,"-c",code,str(out),str(coord)],env=env,cwd=ROOT,capture_output=True,text=True,timeout=420)
        require(rr.returncode==0,"ecarup_finalizer_failed")
        proofs[sid]={"status":"ok","rawSha256":digest,"nationalSha256":d,"coordinateSetSha256":artifact_digest(coord)[0],"artifactSetSha256":artifact_digest(out)[0]}
    except Exception as e:proofs[sid]={"status":"blocked",**err(e)}
    return proofs
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    require(os.environ.get("GITHUB_REF")=="refs/heads/rebuild/v9-20261020" and os.environ.get("GITHUB_EVENT_NAME")=="push","review_branch_only")
    require(not a.out.exists(),"new_generation");a.out.mkdir()
    report={"status":"blocked","publication":False,"admitted":False,"freshAcquisition":False}
    try:
        d=acquire(a.out/"national");pin=a.out/"national/national.json";raw=a.out/"raw.json"
        report["nationalSha256"]=d;report["transportProgress"]={};report["raw"]=collect_raw(raw,diagnostic=report["transportProgress"]);report["freshAcquisition"]=True
        report["rows"]=run_chain(a.out/"chain",pin,d,raw)
        report["status"]="fresh_shared_generation_pass" if all(r["status"]=="ok" for r in report["rows"].values()) else "partial_chain_blocked"
    except urllib.error.HTTPError as e:report.update(httpStatus=e.code,stopOnProviderError=True)
    except Exception as e:report.update(**err(e))
    write(a.out/"proof.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="trace"}))
if __name__=="__main__":main()
