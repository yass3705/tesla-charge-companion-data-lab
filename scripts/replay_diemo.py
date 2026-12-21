from pathlib import Path
import os, json, gzip, math, unicodedata, re
from collections import Counter
from build_switzerland_v9 import collect_national, norm_eid
from refresh_swiss_national import observation_delta, prepare, compile_inventory, index_inventory
tmp=Path(os.environ["RUNNER_TEMP"])
base=tmp/"runtime/data/v9"
import hashlib
hashes=json.loads((tmp/'data-manifest.json').read_bytes())['files']
for file in [base/'switzerland-offers.json',*(base/'switzerland-static').rglob('*')]:
    if file.is_file():assert hashlib.sha256(file.read_bytes()).hexdigest()==hashes[str(file.relative_to(tmp))]
accepted=0
observations=[]
patch=None
def occurrences(directory):
    rows=Counter()
    for tile in json.loads((directory/'manifest.json').read_bytes())['tiles']:
        for s in json.loads(gzip.decompress((directory/tile['file']).read_bytes())):
            rows.update(norm_eid(e) for g in s[8] or [] for e in g[6] or [])
    return rows
def station_rows(directory):
    manifest=json.loads((directory/"manifest.json").read_bytes())
    stations={}
    for tile in manifest["tiles"]:
        for row in json.loads(gzip.decompress((directory/tile["file"]).read_bytes())):
            if row[0] in stations and row != stations[row[0]]:
                stations[row[0]]=None
            else:
                stations[row[0]]=row
    return stations
def norm(s):
    return re.sub(r"[^\w]+"," ", unicodedata.normalize("NFKC",str(s or "")).casefold()).strip()
def distance(a,b):
    lat1,lon1,lat2,lon2=map(math.radians,(a[3],a[4],b[3],b[4]))
    h=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 12742000*math.asin(math.sqrt(h))
for id in (17422231771,17355128090,17299766639,17207827776,17095146676,17005385939):
    if True:
        collection=tmp/f"archive-{id}"
        files,receipt=prepare((tmp/f"{id}.zip").read_bytes(),json.loads((tmp/f"{id}.json").read_bytes()))
        for name,data in files.items():
            p=collection/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(data)
        (collection/"source-receipt.json").write_text(json.dumps(receipt))
        feed=json.loads(files["national/national.json"])
        records=collect_national(feed)
        ids=Counter(norm_eid(x[2]) for x in records)
        print('CH_SCOPE',id,receipt['runId'],receipt['sourceRetrievedAt'],receipt['files']['national/national.json'],len(files['national/national.json']),sorted(feed.keys()),len(feed.get('EVSEData',[])),len(records),len(ids))
        if not records:
            assert feed.get("EVSEData")==[]
            continue
        if id!=17095146676:continue
        assert receipt['runId']==50010460711
        assert receipt['archiveSha256']=='7d4d91bdfa62bb3b8f518730cfe2dc8ae00b83610932ae9d369c395be87300ab'
        from swiss_national_input import validate
        validate(files['national/national.json'])
        out=tmp/f"built-{id}"
        out.mkdir()
        inventory,rates=compile_inventory(collection,base/"switzerland-static",base/"switzerland-offers.json",out)
        old,new=(index_inventory(path) for path in (base/"switzerland-static",out/"switzerland-static"))
        original=station_rows(base/'switzerland-static')
        latest=station_rows(out/'switzerland-static')
        changes=observation_delta(old,new,original,latest,records,ids,occurrences(base/'switzerland-static'),occurrences(out/'switzerland-static'),distance,norm)
        assert changes
        from build_switzerland_v9 import first_num
        statuses=Counter()
        audited={}
        reasons=Counter()
        for _,_,raw,r in records:
            k=norm_eid(raw)
            if k not in changes:continue
            status=str(r.get("EvseStatus") or r.get("Status") or "UNKNOWN")
            statuses[status]+=1
            entry=changes[k]
            fs=[f for f in r.get("ChargingFacilities") or [] if isinstance(f,dict)]
            powers={first_num(f.get("power"),f.get("Power"),f.get("maxPower")) for f in fs}
            kinds={str(f.get("powertype") or f.get("powerType") or "").upper()[:2] for f in fs}
            if r.get("Accessibility") not in ("Free publicly accessible","Paying publicly accessible"):reasons["access"]+=1
            elif powers!={entry["power"]}:reasons["power"]+=1
            elif kinds!={entry["current"]}:reasons["type"]+=1
            else:audited[k]=dict(entry,sourceStatus=status,availabilityApplied=False)
        assert audited
        package=tmp/"candidate"
        package.mkdir()
        offers=json.loads((base/"switzerland-offers.json").read_bytes())
        channels={k:len(offers.get(k,[])) for k in ("directOffers","subscriptionOffers","emspOffers")}
        changeset=dict(base=os.environ["PIN"],receipt=receipt,identityObservations=audited,removed=[],tariffChanges=[],statusChanges=[],runtimeChanges=[],channels=channels,offersSha=hashes["runtime/data/v9/switzerland-offers.json"])
        payload=json.dumps(changeset,sort_keys=True).encode()
        (package/"identity.json").write_bytes(payload)
        applied={}
        for iteration in range(2):
            applied.update(json.loads((package/"identity.json").read_bytes())["identityObservations"])
            assert applied==audited and set(applied)<=old.keys()
        print("QUALIFIED",len(changes),len(audited),reasons,statuses.most_common(6),len(old),len(old.keys()-new.keys()),len(new.keys()-old.keys()),channels,changeset["offersSha"],hashlib.sha256(payload).hexdigest())
        applied.clear()
        assert not applied
        for path,digest in hashes.items():
            if path.startswith("runtime/data/v9/switzerland-") and (tmp/path).exists():assert hashlib.sha256((tmp/path).read_bytes()).hexdigest()==digest
        print("ROLLBACK_OK",len(hashes),rates)
assert (tmp/"candidate/identity.json").is_file()
