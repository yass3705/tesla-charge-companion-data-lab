"""Full retained-artifact → fresh cycle → retained-artifact qualification."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import io
import json
import os
import shutil
import unittest
from unittest.mock import patch
import zipfile

from scripts import reve_es_stream_collect as c, scheduled_v9_reve_candidate as r
from v9_rebuild.reve_stream import FILES, save_checkpoint, validate_checkpoint

NOW=datetime(2026,12,8,19,0,tzinfo=timezone.utc)
HEAD="a"*40

class Runner(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.history={}; self.payloads={}; self.current=100
        self.calls=[]
        seed=self.root/'seed';seed.mkdir()
        state=c.default_state()
        state.update(nextTariffPage=2,nextStatusPage=2,tariffTotalPages=1,statusTotalPages=1,
                     tariffTotalCount=1,statusTotalCount=1,tariffRowsStored=1,statusRowsStored=1,
                     tariffPagesCollected=[1],statusPagesCollected=[1],complete=True,
                     quotaUntil='2026-12-08T19:00:00Z')
        (seed/FILES[0]).write_text(json.dumps(state))
        c.save_gzip(seed/FILES[1],{'old':{'connector_id':'old'}})
        c.save_gzip(seed/FILES[2],{'id:old':{'id':'old'}})
        (seed/FILES[3]).write_text(json.dumps(dict(mode='collect',requestsAttempted=2,requestsSucceeded=2,stateAfter=state)))
        path=self.root/'completed';save_checkpoint(seed,path)
        self.old=validate_checkpoint(path).name
        (path/'receipt.json').write_text(json.dumps(dict(source=r.ID,runId=100,head=HEAD,state='complete',generation=self.old,published=False)))
        self.package(100,[('retained',r.NAME,path)])
        self.clock=NOW

    def metadata(self,n):
        return dict(id=n,workflow_id=r.WORKFLOW,head_sha=HEAD,head_branch='main',status='completed',
                    event='workflow_dispatch',display_title=r.TITLE,run_attempt=1,run_number=n,
                    repository={'full_name':r.REPO})

    def package(self,number,entries):
        self.history[number]=[]
        for i,(_,name,folder) in enumerate(entries):
            archive=io.BytesIO()
            with zipfile.ZipFile(archive,'w') as z:
                pointer=json.loads((folder/'current.json').read_bytes())
                for f in [folder/'current.json',folder/'receipt.json',*
                          [(folder/'generations'/pointer['generation']/n) for n in FILES]]:
                    z.write(f,f.relative_to(folder).as_posix())
            data=archive.getvalue()
            aid=10*number+i
            self.payloads[aid]=data
            self.history[number].append(dict(id=aid,name=name,digest='sha256:'+hashlib.sha256(data).hexdigest(),
                    size_in_bytes=len(data),expired=False,workflow_run=dict(id=number,head_sha=HEAD,head_branch='main')))

    def fake_api(self,path):
        p=path.split('?')[0]; parts=p.split('/')
        if parts[-1]=='zip': return self.payloads[int(parts[-2])]
        if parts[-1]=='artifacts': return json.dumps({'artifacts':self.history[int(parts[-2])]})
        if parts[1]=='workflows':
            return json.dumps({'workflow_runs':[self.metadata(n) for n in sorted(self.history,reverse=True)]})
        return json.dumps(self.metadata(int(parts[-1])))

    def fake_batch(self,spec,work,attempts,workers):
        self.assertEqual((attempts,workers),(1,1))
        cp=work/'checkpoints/ES_reve_stream'
        start=validate_checkpoint(cp); dst=work/'objects'/'ES_reve_stream'/'mock'; data=dst/r.DATA
        data.mkdir(parents=True)
        for f in FILES: shutil.copy2(start/f,data/f)
        def supply(key,endpoint,page):
            self.assertEqual(key,'synthetic-only')
            is_tariff=endpoint.endswith('/tariffs')
            self.calls.append((is_tariff,page))
            total=4 if is_tariff else 2
            return dict(status=200,transportExitCode=0,headers={'total-pages':str(total),'total-count':str(total)},
                        payload=[{'connector_id':str(page)}] if is_tariff else [{'id':str(page)}])
        class Clock(c.datetime):
            @classmethod
            def now(cls, tz=None): return now
        now=self.clock
        with patch.multiple(c,DATA=data,STATE=data/FILES[0],TARIFF_STORE=data/FILES[1],
                            STATUS_STORE=data/FILES[2],LAST_RUN=data/FILES[3],api_get=supply,datetime=Clock),patch.dict(os.environ,REVE_API_KEY='synthetic-only'):
            with unittest.mock.patch('sys.stdout',new=io.StringIO()):
                self.assertEqual(c.collect(),0)
        save_checkpoint(data,cp)
        if not json.loads((data/FILES[0]).read_bytes())['complete']: return {'status':'partial'}
        digest,files=r.artifact_digest(dst)
        return {'status':'complete','sources':[{'artifact':'objects/ES_reve_stream/mock/'+str(r.DATA),'artifact_set_sha256':digest,'files':files}]}

    def one(self,n,clock):
        self.current=n;self.clock=clock
        out=self.root/f'result-{n}'
        # Existing restore() captures the API function as a default; provide a
        # transport-injected wrapper while testing the real restore ZIP checks.
        restore=r.restore
        with patch.multiple(r,api=self.fake_api,restore=lambda run,path,**kw:restore(run,path,get=self.fake_api,**kw),
                            previous_run=lambda run:self.previous(run),
                            read_sources=lambda:[{'id':r.ID}],run_batch=self.fake_batch),patch.dict(os.environ,GITHUB_RUN_ID=str(n),GITHUB_SHA=HEAD):
            r.collect(out,clock=lambda:self.clock)
        entries=[('retained',r.NAME,out/'retained'),('retained-last-complete',r.LAST_GOOD,out/'retained-last-complete')]
        self.package(n,entries)
        return [json.loads((f/'receipt.json').read_bytes()) for _,_,f in entries]

    def previous(self,run):
        # Exercise the unchanged provenance filter before restore.
        return r.previous_run.__wrapped__(run,self.fake_api) if hasattr(r.previous_run,'__wrapped__') else PREV(run,self.fake_api)

    def test_rollover_across_fresh_runner_directories(self):
        a,b=self.one(101,NOW.replace(minute=0,second=0))
        self.assertEqual(a['state'],'partial')
        self.assertEqual(a['parentGeneration'],self.old)
        self.assertEqual(a['lastComplete'],{'runId':100,'generation':self.old})
        self.assertEqual(b['generation'],self.old)
        self.assertEqual(self.calls,[(True,1),(True,2),(True,3),(False,1),(False,2)])
        x,y=self.one(102,NOW.replace(minute=59))
        self.assertEqual(x['state'],'quota');self.assertEqual(x['generation'],a['generation'])
        self.assertEqual(y['generation'],self.old);self.assertEqual(len(self.calls),5)
        z,k=self.one(103,NOW.replace(hour=20,minute=1))
        self.assertEqual(z['state'],'complete');self.assertEqual(z['parentGeneration'],a['generation'])
        self.assertEqual(z['lastComplete'],{'runId':103,'generation':z['generation']})
        self.assertEqual(k['generation'],z['generation']);self.assertNotEqual(k['generation'],self.old)
        self.assertEqual(self.calls[-1],(True,4));self.assertEqual(len(self.calls),6)
        self.assertTrue(all(not rec['published'] for rec in (a,b,x,y,z,k)))

    def test_missing_last_good_mirror_fails_closed(self):
        self.one(101,NOW)
        self.history[101]=[self.history[101][0]]
        with self.assertRaisesRegex(ValueError,'checkpoint unavailable'):
            self.one(102,NOW.replace(hour=20,minute=1))
        self.assertEqual(len(self.calls),5)

PREV=r.previous_run
if __name__=='__main__':unittest.main()
