"""Read-only Data Lab admission for complete FR tariff-refresh batches, not prices."""
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from pathlib import Path
import json
import os
import subprocess


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def admit(offset, ids, ledger, checked, rows, now, size):
    members=ids[offset:offset+size]
    if (type(offset)!=int or offset<0 or offset%size or not members
            or ledger['mode']!='full' or ledger['completed'].count(offset)!=1
            or set(members).intersection((ledger.get('pending') or {}).get('pks',[]))
            or len(ids)!=len(set(ids))):
        raise ValueError('incomplete-or-ambiguous')
    stamps=[]
    for k in members:
        try:
            stamp=datetime.fromisoformat(checked[k])
        except (ValueError,KeyError,TypeError):
            raise ValueError('undated') from None
        if not stamp.tzinfo or not now-timedelta(days=7)<=stamp<=now:
            raise ValueError('expired-or-future')
        stamps.append(stamp)
        row=rows.get(k)
        if not row or not row.get('tariffHash') or not isinstance(row['tariff'].get('evses'),list):
            raise ValueError('missing-tariff-record')
    return dict(offset=offset,count=len(members),membership=digest([[k,checked[k]] for k in members]),
                records=digest([[k,rows[k]] for k in members]),
                earliest=min(stamps).isoformat(),latest=max(stamps).isoformat())


def main():
    from scripts.v9_electroverse_admission import locate, proof, hist, gh, ev
    from scripts.v9_electroverse_cycle import read
    run=gh('actions/runs/'+os.environ['SOURCE_RUN'])
    if run['conclusion']!='success' or run['path']!='.github/workflows/v9-scheduled.yml':
        raise ValueError('wrong source')
    state,phase=locate(run,hist.JOB,[hist.ARTIFACT,'electroverse-cycle-proof'])
    result=proof(phase)
    root=Path('archive')
    cycle=hist.restore(state,root,gh)
    if (result['publication'] is not False or result['status']!='checkpoint'
            or result['phase']!='full' or result['state']!=cycle or cycle['pending']['mode']!='full'):
        raise ValueError('unverified checkpoint')
    src=root/'pending/state'
    ledger=read(src/ev.LEDGER)
    ids=[str(x['electroverseLocationPk']) for x in read(src/ev.MAPPING)['mappings']]
    ids=json.loads(subprocess.check_output(['node','-e',
        "console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).sort((a,b)=>a.localeCompare(b))))"],
        input=json.dumps(ids).encode()))
    cache=src/'data/electroverse/tariff_cache'
    checked=read(cache/'checked-at.json')['checkedAt']
    rows={k:r for p in cache.glob('shard-*.json') for k,r in read(p)['stations'].items()}
    now=datetime.now(timezone.utc)
    output=Path('receipts')
    output.mkdir()
    for offset in ledger['completed']:
        try:
            group=admit(offset,ids,ledger,checked,rows,now,ev.CHUNK_SIZE)
        except ValueError as e:
            print('HOLD',offset,str(e))
            continue
        receipt=dict(schema='data-lab/ev-fr-batch/v1',country='FR',channel='Electroverse',
                     decision='admit-for-offline-qualification',publication=False,
                     issuerRun=int(os.environ['GITHUB_RUN_ID']),issuerHead=os.environ['GITHUB_SHA'],
                     issuedAt=now.isoformat(),run=run['id'],head=run['head_sha'],job=state[1]['id'],
                     artifacts=[[a['id'],a['digest']] for _,_,a in (state,phase)],
                     cycle=cycle,**group)
        (output/f'{offset}.json').write_text(json.dumps(receipt,sort_keys=True,separators=(',',':')))
        print('ADMITTED',offset,group['count'],digest(receipt))


if __name__=='__main__':
    main()
