"""Exact local-only checkpoint for the existing SOC historical collector.
No raw response, header, credential or failed unit is persisted.
"""
import hashlib
import json
import math
import os
import re
import tempfile
import time
from pathlib import Path

def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()

def digest(v):
    return sha_bytes(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode())

def public_value(v,depth=0):
    if depth>40:return False
    if isinstance(v,dict):
        return all(isinstance(k,str) and not re.fullmatch(r"authorization|cookie|set.cookie|api.key|access.token|refresh.token|client.secret|password|credential|headers",k,re.I)
                   and public_value(x,depth+1) for k,x in v.items())
    if isinstance(v,list):return all(public_value(x,depth+1) for x in v)
    if isinstance(v,str):
        return len(v)<=12000 and not re.search(r"authorization\s*:|cookie\s*:|bearer\s+[A-Za-z0-9._-]{12,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.",v,re.I)
    return v is None or type(v) in (bool,int) or (type(v) is float and math.isfinite(v))

class SocCheckpoint:
    def __init__(self,path,binding,plan,expected=None,clock=time.time):
        self.path=Path(path);self.clock=clock
        self.plan=plan
        self.state={"schemaVersion":1,"source":"CH:easy_closeouts","binding":binding,"plan":digest(plan),"notBefore":0,"successes":{}}
        if self.path.is_symlink():raise ValueError("SOC checkpoint symlink")
        if self.path.exists():
            if self.path.stat().st_size>100_000_000:raise ValueError("SOC checkpoint oversized")
            raw=self.path.read_bytes()
            if not expected or sha_bytes(raw)!=expected:raise ValueError("SOC checkpoint trusted digest mismatch")
            v=json.loads(raw)
            if set(v)!=set(self.state) or any(v[k]!=self.state[k] for k in ("schemaVersion","source","binding","plan")) or not isinstance(v["successes"],dict) or type(v["notBefore"]) not in (int,float) or not math.isfinite(v["notBefore"]) or v["notBefore"]<0:
                raise ValueError("SOC checkpoint plan mismatch")
            self.state=v
        elif expected:raise ValueError("SOC checkpoint absent")
        if self.clock()<self.state["notBefore"]:raise ValueError("SOC checkpoint cooldown")
        if set(self.state["successes"])-set(plan):raise ValueError("SOC checkpoint unexpected unit")
        for key,row in self.state["successes"].items():
            if not isinstance(row,dict) or set(row)!={"sha256","value"} or row["sha256"]!=digest(row["value"]) or not self.valid(key,row["value"]):
                raise ValueError("SOC checkpoint invalid unit")
    def valid(self,key,v):
        if not isinstance(v,dict) or set(v)!={"chargePoint","status","directTariffs","error"} or v["chargePoint"]!=self.plan[key]["chargePoint"] or v["status"]!=200 or v["error"] is not None or not isinstance(v["directTariffs"],list) or not public_value(v):return False
        for d in v["directTariffs"]:
            if not isinstance(d,dict) or set(d)!={"detailId","attributes","tariff","emp","cpo"}:return False
            if (d.get("attributes") or {}).get("is_roaming") is not False:return False
            emp=(d.get("emp") or {}).get("id") or ((d.get("emp") or {}).get("attributes") or {}).get("id")
            cpo=(d.get("cpo") or {}).get("id") or ((d.get("cpo") or {}).get("attributes") or {}).get("id")
            if not emp or emp!=cpo:return False
        return True
    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix=".soc-checkpoint-",dir=self.path.parent)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(self.state,f,sort_keys=True,ensure_ascii=False,allow_nan=False)
            os.replace(tmp,self.path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    def get(self,key):
        row=self.state["successes"].get(key)
        return row["value"] if row is not None else None
    def put(self,key,value):
        if key not in self.plan or not self.valid(key,value):raise ValueError("SOC checkpoint unit rejected")
        self.state["successes"][key]={"sha256":digest(value),"value":value}
        self.save()
    def halt(self,seconds=300):
        if type(seconds) is not int or seconds<300:seconds=300
        self.state["notBefore"]=self.clock()+seconds
        self.save()
