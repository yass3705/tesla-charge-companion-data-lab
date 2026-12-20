"""Materialize one verified batch in runner scratch. No API, upload or fallback."""
from datetime import datetime
import json
from pathlib import Path
from ev_native_fr import admit
from store import sha,encode,require


def restore(folder, index_sha, receipt_sha, now):
    raw=(folder/'index.json').read_bytes()
    require(sha(raw)==index_sha,'archive changed')
    index=json.loads(raw)
    names={'checked.json','excluded.json','native.json','irve.json'}|{f'group-{n}.json' for n in range(6)}
    require(index['schema']=='private-fr-group-v1' and index['publication'] is False
            and set(index['files'])==names and index['count']==6000,'unexpected layout')
    def load(name):
        path=folder/name
        require(path.is_file() and not path.is_symlink(),'missing object')
        data=path.read_bytes()
        require(sha(data)==index['files'][name],'object changed')
        return json.loads(data)
    r=load('native.json')
    require(index['files']['native.json']==receipt_sha and sha(encode(r))==receipt_sha
            and r['country']=='FR' and r['channel']=='Electroverse' and not r['publication']
            and r['decision']=='admit-for-offline-qualification'
            and index['offset']==r['offset'] and index['count']==r['count'],'wrong receipt')
    times=load('checked.json')
    rows=[item for n in range(6) for item in load(f'group-{n}.json')]
    mapping=load('irve.json')
    keys=[k for k,_ in times]
    require(len(set(keys))==len(keys)==6000 and keys==[k for k,_ in rows]
            ==[str(m['electroverseLocationPk']) for m in mapping],'wrong membership')
    require(sha(encode(times))==r['membership'] and sha(encode(rows))==r['records'],'wrong records')
    checked,records=dict(times),dict(rows)
    def validate(clock):
        group=admit(0,keys,dict(mode='full',completed=[0]),checked,records,clock,6000)
        require(all(r[k]==v for k,v in group.items() if k!='offset'),'unbound group')
    validate(datetime.fromisoformat(r['issuedAt']))
    try:
        validate(now)
    except ValueError as error:
        if str(error)=='expired-or-future':
            return None
        raise
    return r,keys,checked,records,mapping,load('excluded.json')
