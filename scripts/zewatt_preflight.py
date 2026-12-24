"""Stop a scheduled Ze-Watt collection if the preceding provider denial remains in force."""
import datetime,hashlib,io,json,os,subprocess,zipfile
LAB="yass3705/tesla-charge-companion-data-lab"
RID=1339783323; WF=425938005
def get(path,binary=False):
 b=subprocess.check_output(["gh","api","repos/"+LAB+"/"+path],timeout=45)
 return b if binary else json.loads(b)
def dt(s):return datetime.datetime.fromisoformat(s.replace("Z","+00:00"))
def allow(d,created,now):
 p=d.get("providerStop")
 if not p:return True
 status=p.get("status");seconds=p.get("retryAfterSeconds")
 # An explicit access refusal is not an ordinary timeout; a new grant is required.
 if status in (401,403) or type(seconds) is not int or seconds<0:return False
 return now>=created+datetime.timedelta(seconds=max(900 if status==429 else 0,seconds))
def main():
 if os.environ.get("GITHUB_REPOSITORY")!=LAB or os.environ.get("GITHUB_REF")!="refs/heads/main" or os.environ.get("GITHUB_EVENT_NAME")!="schedule":raise ValueError("scheduled main only")
 now=datetime.datetime.now(datetime.timezone.utc)
 current=get("actions/runs/"+os.environ["GITHUB_RUN_ID"])
 if current["workflow_id"]!=WF or current["repository"]["id"]!=RID or current["run_attempt"]!=1:raise ValueError("run provenance")
 artifacts=[]
 for name in ("tcc-v9-failure-FR_zewatt","tcc-v9-collection-FR_zewatt"):
  r=get("actions/artifacts?name="+name+"&per_page=100")
  if r["total_count"]!=len(r["artifacts"]):raise ValueError("incomplete artifact list")
  artifacts.extend(a for a in r["artifacts"] if a["workflow_run"]["head_branch"]=="main" and a["workflow_run"]["id"]!=current["id"])
 artifacts.sort(key=lambda x:(dt(x["created_at"]),x["id"]),reverse=True)
 if not artifacts:return
 a=artifacts[0];o=a["workflow_run"];run=get("actions/runs/"+str(o["id"]))
 if run["repository"]["id"]!=RID or run["workflow_id"]!=WF or run["event"]!="schedule" or run["head_branch"]!="main" or run["run_attempt"]!=1 or run["head_sha"]!=o["head_sha"]:raise ValueError("prior source provenance")
 if a["name"]=="tcc-v9-collection-FR_zewatt":return
 if a["expired"]:raise ValueError("last failure receipt expired")
 raw=get("actions/artifacts/"+str(a["id"])+"/zip",True)
 if a["digest"]!="sha256:"+hashlib.sha256(raw).hexdigest() or len(raw)!=a["size_in_bytes"]:raise ValueError("failure archive digest")
 with zipfile.ZipFile(io.BytesIO(raw)) as z:
  if z.testzip() is not None:raise ValueError("failure archive CRC")
  hits=[x for x in z.namelist() if x.endswith("/diagnostic.json")]
  if not hits:
   # Only previously recorded legacy failure, no provider status recorded and no new typed diagnostic yet.
   if a["id"]==17654148956 and run["id"]==51313715878:return
   raise ValueError("missing prior typed failure")
  if len(hits)!=1:raise ValueError("ambiguous prior diagnostic")
  d=json.loads(z.read(hits[0]))
  if d.get("source")!="FR:zewatt" or d.get("mode")!="review_only" or d.get("publication") is not False:raise ValueError("prior diagnostic identity")
 if not allow(d,dt(a["created_at"]),now):raise ValueError("prior provider scope still held")
if __name__=="__main__":main()
