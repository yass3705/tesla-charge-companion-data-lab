"""Full retained-artifact → fresh cycle → retained-artifact qualification."""
from datetime import datetime, timedelta, timezone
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
        self.calls=[]; self.injected=[]; self.times={100:NOW-timedelta(hours=1)}; self.failed=set()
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
                    repository={'full_name':r.REPO},created_at=self.times[n].isoformat(),
                    conclusion='failure' if n in self.failed else 'success')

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
            if self.injected:
                status, code, headers = self.injected.pop(0)
                if status != 200:
                    return dict(status=status,transportExitCode=code,headers=headers,payload=None)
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
                result=c.collect()
        self.assertIn(result,(0,1))
        save_checkpoint(data,cp)
        if not json.loads((data/FILES[0]).read_bytes())['complete']: return {'status':'partial'}
        digest,files=r.artifact_digest(dst)
        return {'status':'complete','sources':[{'artifact':'objects/ES_reve_stream/mock/'+str(r.DATA),'artifact_set_sha256':digest,'files':files}]}

    def one(self,n,clock,expected_error=None):
        self.current=n;self.clock=clock;self.times[n]=clock
        out=self.root/f'result-{n}'
        # Existing restore() captures the API function as a default; provide a
        # transport-injected wrapper while testing the real restore ZIP checks.
        restore=r.restore
        with patch.multiple(r,api=self.fake_api,restore=lambda run,path,**kw:restore(run,path,get=self.fake_api,**kw),
                            previous_run=lambda run:self.previous(run),
                            read_sources=lambda:[{'id':r.ID}],run_batch=self.fake_batch),patch.dict(os.environ,GITHUB_RUN_ID=str(n),GITHUB_SHA=HEAD):
            if expected_error:
                with self.assertRaisesRegex(RuntimeError,expected_error):
                    r.collect(out,clock=lambda:self.clock)
                if not (out/'retained'/'receipt.json').exists():
                    return None
                self.failed.add(n)
            else:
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

    def fail_with(self, status, code=0, headers=None):
        self.injected=[(status,code,headers or {})]
        return self.one(102,NOW+timedelta(hours=1),expected_error="Supplier batch failed")

    def decide(self,n,clock):
        from scripts.reve_cadence_shadow import decide,validate_zip
        details=self.history[n][0]
        run=self.metadata(n)
        reader=lambda record:validate_zip(self.payloads[details["id"]], details["size_in_bytes"], details["digest"], record)
        return decide([run],clock,reader)

    def test_verified_503_only_retries_same_cursor_after_wait(self):
        self.one(101,NOW)
        a,b=self.fail_with(503,headers={"retry-after":"7200"})
        self.assertEqual(a["retryPolicy"],"one_transient_v1")
        self.assertEqual(a["parentRunId"],101)
        self.assertEqual(b["generation"],self.old)
        self.assertEqual(self.decide(102,NOW+timedelta(hours=2))["decision"],"wait_transient_retry")
        self.assertIsNone(self.one(103,NOW+timedelta(hours=2),expected_error="not eligible"))
        self.assertEqual(len(self.calls),6)
        self.assertEqual(self.decide(102,NOW+timedelta(hours=3))["decision"],"eligible_transient_retry")
        z,k=self.one(104,NOW+timedelta(hours=3))
        self.assertEqual((self.calls[-2:],z["parentGeneration"],z["state"]),([(True,4),(True,4)],a["generation"],"complete"))
        self.assertEqual(k["generation"],z["generation"])

    def test_repeat_after_429_preserves_bound_and_last_good(self):
        self.one(101,NOW)
        self.fail_with(0,28)
        self.injected=[(429,0,{"retry-after":"5400"})]
        x,k=self.one(103,NOW+timedelta(hours=2))
        self.assertEqual((x["state"],x["retryOf"],k["generation"]),("quota",102,self.old))
        self.assertEqual(self.decide(103,NOW+timedelta(hours=3))["decision"],"wait")
        self.injected=[(503,0,{})]
        y,k=self.one(104,NOW+timedelta(hours=4),expected_error="Supplier batch failed")
        self.assertEqual((y["retryOf"],k["generation"]),(102,self.old))
        self.assertEqual(self.decide(104,NOW+timedelta(hours=5))["decision"],"blocked")
        calls=len(self.calls)
        self.one(105,NOW+timedelta(hours=5),expected_error="Supplier batch failed")
        self.assertEqual(len(self.calls),calls)

    def test_access_denial_and_corrupt_retry_artifact_fail_closed(self):
        self.one(101,NOW)
        self.fail_with(403)
        self.assertEqual(self.decide(102,NOW+timedelta(hours=2))["decision"],"blocked")
        self.payloads[1020]+=b"corruption"
        with self.assertRaisesRegex(ValueError,"ZIP integrity"):
            self.one(103,NOW+timedelta(hours=2))
        self.assertEqual(len(self.calls),6)

    def test_missing_last_good_mirror_fails_closed(self):
        self.one(101,NOW)
        self.history[101]=[self.history[101][0]]
        with self.assertRaisesRegex(ValueError,'checkpoint unavailable'):
            self.one(102,NOW.replace(hour=20,minute=1))
        self.assertEqual(len(self.calls),5)

PREV=r.previous_run
if __name__=='__main__':unittest.main()
