"""OFEN / ich-tanke-strom.ch, diagnostic only. Commercial use requires prior OFEN consent."""
import math, urllib.error, collections, json, hashlib, gzip, os, re, sys, zipfile, time, urllib.request, urllib.parse
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone
from build_switzerland_v9 import collect_national, coords
from refresh_swiss_national import prepare

root=Path(os.environ['RUNNER_TEMP'])
base='https://api.emobility-prod.prometheon.bfe.admin.ch/ocpi/'
sha=lambda b:hashlib.sha256(b).hexdigest()
def norm(v):
    return re.sub(r'[-*\s]','',str(v or '').upper())
def key(x):
    k=tuple(x[f] for f in ('country_code','party_id','id'))
    assert all(k)
    return k
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

def pages(module,get):
    url=base+module+'?limit=1000&offset=0'
    rows,receipts=[],[]
    total=None
    while url:
        assert len(receipts)<50
        h,b=get(url)
        j=json.loads(b)
        assert j['status_code']==1000 and isinstance(j['data'],list)
        n=int(h['X-Total-Count'])
        if total is None: total=n
        assert total==n and 0<len(j['data'])<=int(h['X-Limit'])<=1000
        receipts.append(dict(offset=len(rows),count=len(j['data']),total=n,hash=sha(b),timestamp=j.get('timestamp')))
        print(module,receipts[-1],flush=True)
        rows.extend(j['data'])
        link=h.get('Link')
        if not link:break
        match=re.search(r'<([^>]+)>;\s*rel="?next',link)
        assert match, 'malformed Link'
        url=urllib.parse.urljoin(url,match[1])
        u=urllib.parse.urlsplit(url)
        params=urllib.parse.parse_qs(u.query)
        assert url.split('?')[0]==base+module and params.get('offset')==[str(len(rows))] and set(params)<= {'offset','limit'}
        assert 1<=int(params.get('limit',['1000'])[0])<=1000
    assert len(rows)==total and len({key(x) for x in rows})==total
    return rows,receipts

def get(url):
    time.sleep(.5)
    req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'TCC-Data-Lab/1.0'})
    with urllib.request.build_opener(NoRedirect).open(req,timeout=90) as r:
        assert r.status==200
        return r.headers,r.read()

def test():
    def fake(url):
        i=int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)['offset'][0])
        h={'X-Total-Count':2,'X-Limit':1000}
        if not i:h['Link']='<'+base+'locations?offset=1&limit=1000>; rel="next"'
        return h,json.dumps(dict(status_code=1000,data=[dict(id=str(i),country_code='CH',party_id='ABC')])).encode()
    assert len(pages('locations',fake)[0])==2
    for bad in (lambda url:({'X-Total-Count':2,'X-Limit':1000},fake(url)[1]),lambda url:fake(base+'locations?offset=0')):
        try:pages('locations',bad)
        except AssertionError:continue
        raise ValueError('partial or duplicate page accepted')
    assert key(dict(country_code='CH',party_id='ABC',id='1'))!=key(dict(country_code='CH',party_id='DEF',id='1'))
if '--test' in sys.argv:
    test()
    sys.exit()

def load(p):
    b=(root/p).read_bytes()
    assert sha(b)==hashes[p]
    return json.loads(gzip.decompress(b) if p.endswith('.gz') else b)
manifest=(root/'data-manifest.json').read_bytes()
assert sha(manifest)==json.loads((root/'current.json').read_bytes())['manifestSha256']
hashes=json.loads(manifest)['files']
files,receipt=prepare((root/'archive.zip').read_bytes(),json.loads((root/'artifact.json').read_bytes()))
rawrows=collect_national(json.loads(files['national/national.json']))
diemo=Counter(norm(row[2]) for row in rawrows)
dg={norm(row[2]):coords(row[3]) for row in rawrows}
og,tg={},{}

prefix='runtime/data/v9/switzerland-'
from collections import defaultdict
operator={}
rawold=set()
forms=defaultdict(set)
old=Counter()
for tile in load(prefix+'static/manifest.json')['tiles']:
    for s in load(prefix+'static/'+tile['file']):
        for group in s[8] or []:
            for ev in group[6] or []:
                old[norm(ev)]+=1
                operator[norm(ev)]=s[5]
                rawold.add(ev)
                forms[norm(ev)].add(ev)
                tg[norm(ev)]=s[3:5]
offers=load(prefix+'offers.json')
loc,lp=pages('locations',get)
rates,tp=pages('tariffs',get)
now=datetime.now(timezone.utc)
index={key(t):t for t in rates}
seen=Counter()
countries=Counter()
stats=defaultdict(Counter)
dates=defaultdict(lambda:defaultdict(list))
def age(k,name,obj):
    try:
        d=datetime.fromisoformat(obj['last_updated'].replace('Z','+00:00'))
        days=(now-d).days
        dates[k][name].append(d.astimezone(timezone.utc).isoformat())
        bucket='future' if days<0 else '0-7d' if days<=7 else '8-30d' if days<=30 else 'older'
    except (KeyError,ValueError,TypeError,AttributeError):bucket='unknown'
    stats[k][name+'_'+bucket]+=1
for t in rates:
    k='/'.join(key(t)[:2])
    stats[k]['tariffs']+=1
    age(k,'price',t)
missing=Counter()
used=set()
samples={}
for l in loc:
    owner=key(l)[:2]
    k='/'.join(owner)
    c=stats[k]
    countries[l.get('country')]+=1
    if l.get('country') not in ('CHE','CH') or l.get('publish') is False:
        c['excluded']+=1
        continue
    c['locations']+=1
    age(k,'site',l)
    if not l.get('evses'):c['emptyLocations']+=1
    for e in l.get('evses') or []:
        c['evses']+=1
        age(k,'evse',e)
        if norm(e.get('evse_id')):
            seen[norm(e['evse_id'])]+=1
            og[norm(e['evse_id'])]=[l.get('coordinates',{}).get(z) for z in ('latitude','longitude')]
        else:c['noEvseId']+=1
        for p in e.get('connectors') or []:
            c['connectors']+=1
            refs={owner+(r,) for r in p.get('tariff_ids') or []}
            found=refs & index.keys()
            used.update(found)
            missing.update(refs-found)
            state='unreferenced' if not refs else 'missing' if not found else 'partial' if found!=refs else 'single' if len(found)==1 else 'multiple'
            c[state]+=1
            if state in ('single','missing') and state not in samples:
                samples[state]=[key(l),e.get('uid'),p['id'],sorted(refs)]
            if state=='single':
                t=index[next(iter(found))]
                if t.get('type')=='AD_HOC_PAYMENT' and t.get('currency')=='CHF':
                    dims=tuple(sorted({b['type'] for el in t.get('elements',[]) for b in el.get('price_components',[])}))
                    c['adhoc_dims_'+','.join(dims)]+=1
                    if any(el.get('restrictions') for el in t.get('elements',[])):c['adhocRestricted']+=1
                c['single_'+str(t.get('currency'))+'_'+str(t.get('type'))]+=1
def diff(other):
    common=seen.keys()&other.keys()
    gps=Counter()
    lookup=dg if other is diemo else tg
    for i in common:
        if seen[i]!=1 or other[i]!=1:continue
        try:
            a,b,c,d=map(lambda v:math.radians(float(v)),[*og[i],*lookup[i]])
            dist=12742000*math.asin(math.sqrt(math.sin((a-c)/2)**2+math.cos(a)*math.cos(c)*math.sin((b-d)/2)**2))
            gps['within20m' if dist<=20 else 'over20m']+=1
        except (TypeError,ValueError):gps['unknown']+=1
    return dict(gps=gps,shared=len(common),uniqueBoth=sum(seen[k]==other[k]==1 for k in common),onlyOCPI=len(seen.keys()-other.keys()),onlyOther=len(other.keys()-seen.keys()),otherUniqueKeys=len(other))
totals=sum(stats.values(),Counter())
assert sum(totals[k] for k in ('single','multiple','partial','missing','unreferenced'))==totals['connectors']
checks={}
for state in ('single','missing'):
    if state not in samples:continue
    ref=samples[state][-1][0]
    if not all(re.fullmatch(r'[a-zA-Z0-9_-]+',s) for s in ref):continue
    try:
        h,b=get(base+'tariffs/'+'/'.join(ref))
        j=json.loads(b)
        checks[state]=dict(http=200,code=j['status_code'],identity=key(j['data'])==tuple(ref) if j.get('data') else False)
    except urllib.error.HTTPError as err:
        if err.code!=404:raise
        checks[state]=dict(http=404)
grid=defaultdict(list)
def cell(a,b):return int(a*1000),int(b*1000)
rawnew=set()
uids=set()
for l in loc:
    for e in l.get('evses') or []:
        if e.get('evse_id'):rawnew.add(e['evse_id'])
        if e.get('uid'):uids.add(norm(e['uid']))
    try:a,b=[float(l['coordinates'][z]) for z in ('latitude','longitude')]
    except (TypeError,KeyError,ValueError):continue
    grid[cell(a,b)].append((a,b,l))
from build_switzerland_v9 import first_num
dr={norm(row[2]):row[3] for row in rawrows}
access=Counter()
profiles=Counter()
accessProfile=Counter()
plugs=Counter()
where=Counter()
gap=Counter()
operators=defaultdict(Counter)
examples={}
for k in sorted(old.keys()-seen.keys()):
    op=str(operator[k])
    if diemo[k]==1:
        rec=dr[k]
        access[str(rec.get('Accessibility'))]+=1
        where[str(rec.get('AccessibilityLocation'))]+=1
        profile=' | '.join(sorted(set(str(x) for x in rec.get('Plugs') or [])))
        plugs[profile]+=1
        accepted=bool(re.search(r'ccs combo 2|type[ _-]?2',profile,re.I))
        power=any((first_num(f.get('power'),f.get('Power'),f.get('maxPower')) or 0)>0 for f in rec.get('ChargingFacilities') or [] if isinstance(f,dict))
        profiles[str((accepted,power))]+=1
        accessProfile[str((rec.get('Accessibility'),accepted,power))]+=1
    else: profiles['multiple' if diemo[k] else 'absent']+=1
    try:
        a,b=map(float,tg[k])
        i,j=cell(a,b)
        near=[l for x in range(i-1,i+2) for y in range(j-1,j+2) for c,d,l in grid[x,y] if math.hypot((a-c)*111320,(b-d)*111320*math.cos(math.radians(a)))<=20]
        es=[e for l in near for e in l.get('evses') or []]
        cat='far' if not near else 'empty' if not es else 'missingId' if any(not norm(e.get('evse_id')) for e in es) else 'other'
    except (TypeError,ValueError):cat='badGPS'
    for field in ['total',cat,'DIEMO' if k in diemo else 'noDIEMO']:
        gap[field]+=1
        operators[op][field]+=1
    gap['duplicate']+=old[k]>1
    gap['uidHint']+=k in uids
    examples.setdefault(cat,(op,k))
print('BREAKDOWN',gap,examples,'rawShared',len(rawold&rawnew),'blank',old[''],'collisions',sum(len(v)>1 for v in forms.values()))
for op in sorted(operators,key=lambda o:-operators[o]['total'])[:12]:print('DELTA',op,dict(operators[op]))
for label,h in [('ACCESS',access),('WHERE',where),('PROFILES',profiles),('PLUGS',plugs)]:print(label,h.most_common(12))
print('CROSS',dict(accessProfile))
report=dict(accessProfile=accessProfile,access=access,profiles=profiles,plugs=plugs,gapByOperator=operators,checks=checks,source='OFEN / ich-tanke-strom.ch',commercialUse='prior OFEN consent required',publication=False,
    checkedAt=now.isoformat(),pages=dict(locations=lp,tariffs=tp),countries=countries,totals=totals,operators=stats,
    updated={k:{n:[min(v),max(v)] for n,v in m.items()} for k,m in dates.items()},samples=samples,
    uniqueTariffsUsed=len(used),unresolvedTariffKeys=len(missing),diemo=diff(diemo),diemoAt=receipt['sourceRetrievedAt'],
    tcc=diff(old),base=os.environ['PIN'],unchangedOffers={k:len(offers.get(k,[])) for k in ('directOffers','subscriptionOffers','emspOffers')},
    offerSha=hashes[prefix+'offers.json'],removed=[],priceUpdates=[])
print('REPORT',json.dumps({k:v for k,v in report.items() if k not in ('operators','updated','pages','gapByOperator')}))
for k in sorted(stats):
    print('CPO',k,stats[k]['locations'],stats[k]['connectors'],stats[k]['single'],stats[k]['missing'],stats[k]['site_older'],stats[k]['price_older'])
(root/'ofen-report.json').write_text(json.dumps(report,indent=2))
