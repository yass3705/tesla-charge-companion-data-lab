import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import reve_checked_recovery as r

NOW = datetime(2026, 12, 16, 10, tzinfo=timezone.utc)
WINDOW = (NOW-timedelta(hours=2)).isoformat()
T = 'V9 REVE bounded stream'
def make_row(id,num,conclusion):
    return dict(id=id,run_number=num,display_title=T,status='completed',conclusion=conclusion,
        head_sha=r.OLD_HEAD,head_branch='main',workflow_id=1,run_attempt=1,
        event='workflow_dispatch',repository={'full_name':'repo'},updated_at=WINDOW)

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.current=make_row(900,10,None)
        self.rows=[make_row(r.FAILED[0],9,'failure'),make_row(r.FAILED[1],8,'failure'),make_row(r.GOOD,7,'success')]
        self.active=[]
        self.artifacts={r.GOOD:[dict(id=r.ARTIFACT,expired=False,digest='sha256:'+r.ARCHIVE,name='checkpoint')]}
        self.worker=SimpleNamespace(WORKFLOW=1,TITLE=T,REPO='repo',NAME='checkpoint',api=self.api)
    def api(self,path):
        if '&status=' in path:
            rows=self.active if 'status=in_progress&' in path else []
            return json.dumps({'workflow_runs':rows,'total_count':len(rows)}).encode()
        if 'artifacts?' in path:
            a=self.artifacts.get(int(path.split('/')[2]),[])
            return json.dumps({'artifacts':a,'total_count':len(a)}).encode()
        return json.dumps({'workflow_runs':self.rows}).encode()
    def test_exact_parent_is_accepted(self):
        self.assertEqual(r.verify_history(self.current,self.worker,NOW)['id'],r.GOOD)
    def test_extra_run_cannot_replay_reviewed_recovery(self):
        self.rows.insert(0,make_row(99,9,'failure'))
        with self.assertRaisesRegex(ValueError,'history has changed'):
            r.verify_history(self.current,self.worker,NOW)
    def test_no_skip_if_checkpoint_exists(self):
        self.artifacts[r.FAILED[0]]=[{'name':'checkpoint'}]
        with self.assertRaisesRegex(ValueError,'has a checkpoint'):
            r.verify_history(self.current,self.worker,NOW)
    def test_no_skip_under_quota(self):
        self.rows[0]['updated_at']=(NOW-timedelta(minutes=1)).isoformat()
        with self.assertRaisesRegex(ValueError,'active quota'):
            r.verify_history(self.current,self.worker,NOW)
    def test_no_active_worker(self):
        self.active=[{'id':99,'display_title':T}]
        with self.assertRaisesRegex(ValueError,'queue'):
            r.verify_history(self.current,self.worker,NOW)
    def test_requires_an_explicit_manual_first_attempt(self):
        self.current['event']='schedule'
        with self.assertRaisesRegex(ValueError,'manual'):
            r.verify_history(self.current,self.worker,NOW)
    def test_wrong_artifact_is_refused(self):
        self.artifacts[r.GOOD][0]['digest']='sha256:'+'x'*64
        with self.assertRaisesRegex(ValueError,'artifact'):
            r.verify_history(self.current,self.worker,NOW)
    def test_only_exact_page_450_and_no_cooldown(self):
        state=dict(complete=False,tariffPagesCollected=list(range(1,462)),statusPagesCollected=list(range(1,450)),
            tariffTotalPages=461,statusTotalPages=450,nextTariffPage=462,nextStatusPage=450)
        w=SimpleNamespace(FILES=['state'],read=lambda p:state)
        folder=__import__('pathlib').Path(r.GENERATION)
        r.verify_cursor(folder,w,NOW)
        state['cooldownUntil']=(NOW+timedelta(minutes=1)).isoformat()
        with self.assertRaisesRegex(ValueError,'waiting'):
            r.verify_cursor(folder,w,NOW)
        state.pop('cooldownUntil')
        state['nextStatusPage']=448
        with self.assertRaisesRegex(ValueError,'final status page'):
            r.verify_cursor(folder,w,NOW)
if __name__=='__main__': unittest.main()
