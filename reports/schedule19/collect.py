"""Only Actions run/job metadata, GET only. No dispatch or source access."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json,subprocess,os
cache=Path(os.getenv('CACHE','/tmp/wcache'))
cache.mkdir(exist_ok=True)
def get(key,path):
 f=cache/key
 if not f.exists():
  data=subprocess.check_output(['gh','api','repos/yass3705/tesla-charge-companion-data-lab/actions/'+path])
  json.loads(data)
  f.write_bytes(data)
 return json.loads(f.read_bytes())
def runs(event):
 all=[]
 for page in range(1,11):
  d=get(event+str(page),f'workflows/425938005/runs?event={event}&created=2026-12-11T00:00:00Z..2026-12-19T10:09:00Z&per_page=100&page={page}')
  all.extend(d['workflow_runs'])
  if len(all)>=d['total_count']:break
 assert len(set(r['id'] for r in all))==d['total_count']
 return all
def examine(r):
 i=r['id']
 jobs=get(str(i),f'runs/{i}/attempts/1/jobs?per_page=100')
 assert jobs['total_count']==len(jobs['jobs'])
 return {**{k:r[k] for k in ('id','head_sha','created_at','event','display_title','run_started_at','run_attempt','conclusion','updated_at')},'bot':r['actor']['login']=='github-actions[bot]','jobs':[{k:j.get(k) for k in ('name','created_at','started_at','completed_at','conclusion','id')} for j in jobs['jobs'] if j['conclusion']!='skipped']}
if __name__=='__main__':
 items=runs('schedule')+runs('workflow_dispatch')
 print(len(items),flush=True)
 with ThreadPoolExecutor(5) as pool:
  out=list(pool.map(examine,items))
 (cache/'runs.json').write_text(json.dumps(out))
