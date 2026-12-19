"""Consume only sealed cycle state. Does not call the provider or publish."""
import json,io,zipfile,hashlib
from pathlib import Path
from scripts.v9_global_closure import gh,REPO_ID
from scripts import v9_electroverse_cycle_history as history
from scripts.v9_electroverse_cycle import validate_baseline,checked,read,ev

def latest(name):
    meta=gh('actions/artifacts?per_page=10&name='+name)['artifacts'][0]
    origin=meta['workflow_run']
    assert not meta['expired'] and origin['head_branch']=='main' and origin['repository_id']==REPO_ID
    run=gh('actions/runs/'+str(origin['id']))
    assert run['head_sha']==origin['head_sha'] and run['run_attempt']==1
    print(name,run['id'],meta['id'],meta['digest'])
    return run,meta

def inspect():
    run,a=latest(history.ARTIFACT)
    assert history.identity(run,425938005,REPO_ID)
    job,=[j for j in history.all_items(gh,f"actions/runs/{run['id']}/jobs?per_page=100","jobs") if j['name']==history.JOB]
    assert job['head_sha']==run['head_sha'] and job['conclusion']=='success'
    root=Path('state')
    history.restore((run,job,a),root,gh)
    _,base,parent=validate_baseline(root/'baseline')
    state=root/'pending/state'
    if not state.exists():print('No partial checkpoint');return
    ledger=read(state/ev.LEDGER)
    mapping=read(state/ev.MAPPING)['mappings']
    done=ledger['completed']
    ids=[str(row['electroverseLocationPk']) for row in mapping]
    assert len(set(ids))==len(ids)
    old,new=checked(base),checked(state)
    print('GROUPS',ledger['mode'],len(ids),len(done),bool(ledger['pending']),len(old),len(new))
    print('FIELDS',sorted(mapping[0].keys()))
    delta={}
    for i in range(128):
        name=f'shard-{i:03d}.json'
        before=read(base/ev.CACHE/name)['stations']
        after=read(state/ev.CACHE/name)['stations']
        for k,r in after.items():
            if k not in before or r['tariffHash']!=before[k]['tariffHash']:delta[k]=r
    print('CHANGES',len(delta))
    if delta:
        sample=next(iter(delta.values()))
        print('STRUCTURE',sorted(sample),sorted(sample['tariff']))
    if ledger['mode']!='full':return
    for offset in done:
        keys=ids[offset:offset+ev.CHUNK_SIZE]
        print('COMPLETE',offset,len(keys),sum(k in delta for k in keys),sum(str(new.get(k,''))>str(old.get(k,'')) for k in keys))
if __name__=='__main__':inspect()
