"""Read a pre-approved immutable checkout. Never fetch, modify or export source records."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess

from ev_native_fr import admit
from restore_group import restore
from store import encode, require, sha


def head(folder):
    return subprocess.check_output(['git','-C',str(folder),'rev-parse','HEAD'],text=True).strip()


def group(folder, origin, now):
    require(set(origin)=={'archive','index','receipt','sourceRun','sourceHead','offset'}
            and re.fullmatch('[a-f0-9]{40}',origin['archive']) and head(folder)==origin['archive']
            and not (folder/'index.json').is_symlink(),'wrong archive')
    restored=restore(folder,origin['index'],origin['receipt'],now)
    require(restored is not None,'expired group')
    old,ids,checked,rows,_,_=restored
    require(old['schema']=='data-lab/ev-fr-batch/v1' and old['run']==origin['sourceRun']
            and old['head']==origin['sourceHead'] and old['offset']==origin['offset']
            and old['offset']>=0 and old['offset']%6000==0
            and datetime.fromisoformat(old['issuedAt'])<=now,'invalid source')
    require(all(str(rows[k]['electroverseLocationPk'])==k for k in ids),'wrong location')
    return restored


def calculate(restored, origin, issuer, when, fixture):
    old,ids,checked,rows,_,_=restored
    facts=admit(0,ids,dict(mode='full',completed=[0]),checked,rows,when,6000)
    require(len(ids)==6000 and all(old[k]==v for k,v in facts.items() if k!='offset'),
            'group evidence mismatch')
    facts['offset']=origin['offset']
    require(issuer['run']!=old['issuerRun'] and issuer['run']>0
            and re.fullmatch('[a-f0-9]{40}',issuer['head']),'wrong issuer')
    return dict(facts,schema='data-lab/ev-fr-batch/v1',channel='Electroverse',country='FR',
                run=origin['sourceRun'],head=origin['sourceHead'],job=old['job'],
                artifacts=old['artifacts'],cycle=old['cycle'],origin=origin,
                issuerRun=issuer['run'],issuerHead=issuer['head'],issuedAt=when.isoformat(),
                fixture=fixture,publication=False,decision='admit-for-protected-preparation')


def context(repo_id, folder):
    env=os.environ
    fixture=env.get('EV_MODE')=='fixture'
    require(fixture or (env.get('EV_MODE')=='protected' and env['GITHUB_REPOSITORY_ID']==repo_id
            and env['GITHUB_EVENT_NAME']=='workflow_dispatch' and env['GITHUB_REF']=='refs/heads/main'
            and env['GITHUB_RUN_ATTEMPT']=='1' and env['GITHUB_ACTOR']==env['GITHUB_TRIGGERING_ACTOR']=='yass3705'
            and head(folder)==env['GITHUB_SHA']==env['APPROVED_HEAD']),'unauthorized execution')
    return fixture,dict(run=int(env['GITHUB_RUN_ID']),head=env['GITHUB_SHA'])


def output(name, obj):
    raw=encode(obj)
    with Path(name+'.json').open('xb') as stream:
        stream.write(raw)
    print(name,sha(raw))


if __name__=='__main__':
    fixture,issuer=context('1339783323',Path(__file__).resolve().parents[1])
    origin=json.loads(os.environ['APPROVED_ORIGIN'])
    now=datetime.now(timezone.utc)
    restored=group(Path('bundle'),origin,now)
    output('ev-fr-native',calculate(restored,origin,issuer,datetime.now(timezone.utc),fixture))
