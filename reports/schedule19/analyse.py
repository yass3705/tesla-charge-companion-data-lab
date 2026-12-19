"""From repo root, after collect.py. All dates in December 2026."""
from collect import cache
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from collections import defaultdict,Counter
from pathlib import Path
import subprocess,json,re,yaml,csv,statistics
out=Path(__file__).parent
utc=timezone.utc
paris=ZoneInfo('Europe/Paris')
def day(n):return datetime(2026,12,n,tzinfo=utc)
def stamp(s):return datetime.fromisoformat(s.replace('Z','+00:00'))
def diff(a,b):return int((a-b).total_seconds())
def save(name,rows):
 with (out/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
  w.writeheader();w.writerows(rows)
def plan(sha):
 text=subprocess.check_output(['git','show',sha+':.github/workflows/v9-scheduled.yml']).decode()
 y=yaml.load(text,Loader=yaml.BaseLoader)
 crons=[r['cron'] for r in y['on']['schedule']]
 sources=defaultdict(set)
 for job,j in y['jobs'].items():
  if job in ['prepare-import-inputs','derive-import-candidates','import-canonical-candidates','import']:continue
  matrix=j.get('strategy',{}).get('matrix',{}).get('include')
  branches=re.findall("schedule == '([^']+)' && '([^']+)'",str(matrix))
  for c,data in branches:
   for r in json.loads(data):sources[c].add(job+' ('+r['source'])
  if branches:continue
  for c in re.findall("schedule == '([^']+)'",j.get('if','')):
   if isinstance(matrix,list):
    for r in matrix:sources[c].add(job+' ('+r['source'])
   else:sources[c].add(job)
 assert set(sources)==set(crons),set(crons)-set(sources)
 return sources
def times(c):
 m,h,_,_,w=c.split()
 for d in range(10,20):
  if w!='*' and day(d).strftime('%w') not in w.split(','):continue
  for hour in range(24) if h=='*' else [int(h)]:
   for minute in m.split(','):yield day(d)+timedelta(hours=hour,minutes=int(minute))
def key(j):return j['name'].split(',')[0].rstrip(')')
def stats(a):
 if a:return len(a),statistics.median(a),sorted(a)[(len(a)*95-1)//100],max(a)
def analyse(runs):
 plans={h:plan(h) for h in {r['head_sha'] for r in runs if r['event']=='schedule'}}
 rules=next(iter(plans.values()))
 assert all(p==rules for p in plans.values())
 print('versions',len(plans),'cron',len(rules))
 logs=json.loads((out/"slots-logs.json").read_text())
 events=[];matched=defaultdict(list)
 for r in sorted(runs,key=lambda v:v['created_at']):
  t=stamp(r['created_at']);js=r['jobs'];keys={key(j) for j in js}
  scheduled=r['event']=='schedule'
  candidates=[c for c,ids in rules.items() if ids&keys] if scheduled else []
  if len(candidates)>1:
   logged=logs[str(r['id'])]
   assert logged in candidates
   candidates=[logged]
  if scheduled:assert len(candidates)==1
  prev,c=max(((p,c) for c in candidates for p in times(c) if p<=t),default=(None,''))
  frequent=c in ('17,47 * * * *','27 * * * *')
  if r['run_attempt']!=1:print('rerun',r['id'])
  first=min((j for j in js if j['started_at']),key=lambda j:j['started_at'],default=None)
  start=stamp(first['started_at']) if first else None
  imp=next((j for j in js if key(j)=='prepare-import-inputs'),{})
  row=dict(run=r['id'],sha=r['head_sha'],event=r['event'],bot=r['bot'],title=r['display_title'],cron=c,
     slot_utc=prev.isoformat() if prev and not frequent else '',slot_paris=prev.astimezone(paris).isoformat() if prev and not frequent else '',
     created_utc=t.isoformat(),created_paris=t.astimezone(paris).isoformat(),delay_s=diff(t,prev) if prev and not frequent else '',
     run_start_s=diff(stamp(r['run_started_at']),t) if r['run_attempt']==1 else '',
     first_start_s=diff(start,t) if first else '',first_job_wait_s=diff(start,stamp(first['created_at'])) if first else '',
     first_job=first['id'] if first else '',result=r['conclusion'],prepare=imp.get('conclusion',''),prepare_job=imp.get('id',''),
     jobs=' | '.join(sorted(key(j)+' '+str(j['conclusion']) for j in js)))
  events.append(row)
  if c:matched[c].append(row)
 save('runs.csv',events)
 slots=[];delays=[]
 for c in sorted(rules):
  nominal=[p for p in times(c) if day(12)<=p<day(19)]
  if c in ('17,47 * * * *','27 * * * *'):
   print(c,len(nominal),sum(day(12)<=stamp(r['created_utc'])<day(19) for r in matched[c]))
  for p in nominal:
   found=[r for r in matched[c] if r['slot_utc']==p.isoformat()]
   status='non attribuable' if c in ('17,47 * * * *','27 * * * *') else 'unique' if len(found)==1 else 'collision' if found else 'non retrouvé'
   slots.append(dict(cron=c,utc=p.isoformat(),paris=p.astimezone(paris).isoformat(),jobs=' | '.join(sorted(rules[c])),status=status,runs=' '.join(str(r['run']) for r in found)))
   if status=='unique':delays+=found
   if status in ('collision','non retrouvé'):print(status,p,c,[r['run'] for r in found])
 save('slots.csv',slots)
 print('slots',Counter(r['status'] for r in slots))
 for d in range(12,20):
  a=[r for r in delays if stamp(r['slot_utc']).day==d] if d<19 else [r for r in events if r['slot_utc'] and stamp(r['slot_utc']).day==19]
  print(d,stats([r['delay_s'] for r in a]),stats([r['first_job_wait_s'] for r in a]))
 print('all',stats([r['delay_s'] for r in delays]))
 week=[r for r in events if day(12)<=stamp(r['created_utc'])<day(19)]
 sched=[r for r in week if r['event']=='schedule']
 print('by creation',len(sched),Counter(r['prepare'] for r in sched),Counter(r['result'] for r in sched))
 for field in ['run_start_s','first_start_s','first_job_wait_s']:print(field,stats([r[field] for r in sched if r[field]!='']))
 print('relay',Counter((r['bot'],r['result']) for r in week if r['event']=='workflow_dispatch' and 'REVE' in r['title']))
if __name__=='__main__':analyse(json.loads((cache/'runs.json').read_text()))
