"""Consume only sealed cycle state. Does not call the provider or publish."""
import os,subprocess,json,io,zipfile,hashlib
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
    rid=int(os.environ['PARENT'])
    run=gh(f'actions/runs/{rid}')
    a,=[m for m in gh(f'actions/runs/{rid}/artifacts')['artifacts'] if m['name']==history.ARTIFACT and not m['expired']]
    assert a['id']=={50427000211:17284911641,50565059689:17341621456,50583502505:17349782019}[rid]
    print('SEALED',rid,a['id'],a['digest'])
    Path('group-receipts').mkdir(exist_ok=True)
    def record(status):
        Path('group-receipts/state.json').write_text(json.dumps([rid,a['id'],a['digest'],status]))
    record('no pending checkpoint')
    if os.getenv("PARENT"):assert int(os.environ["PARENT"])==run["id"]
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
    record([ledger['mode'],done,len(ids)])
    if ledger['mode']!='full':return
    ids=json.loads(subprocess.check_output(['node','-e',"process.stdin.on('data',x=>s+=x).on('end',()=>console.log(JSON.stringify(JSON.parse(s).sort((a,b)=>a.localeCompare(b)))));let s=''"],input=json.dumps(ids).encode()))
    groups=[]
    for offset in done:
        keys=ids[offset:offset+ev.CHUNK_SIZE]
        assert not set(keys).intersection((ledger.get('pending') or {}).get('pks',[]))
        groups.append({'offset':offset,'ids':keys})
        print('COMPLETE',offset,len(keys),sum(k in delta for k in keys),sum(str(new.get(k,''))>str(old.get(k,'')) for k in keys))
    if groups:
        Path('groups.json').write_text(json.dumps(dict(parent=parent,groups=groups,run=run['id'],artifact=a['id'])))
if __name__=='__main__':inspect()
