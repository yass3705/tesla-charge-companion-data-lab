import copy
import unittest
from reve_chain import exact_quota_noop, timer_state

class NoopTests(unittest.TestCase):
    def setUp(self):
        self.h = [
            dict(id=102, event="schedule", status="completed", conclusion="success"),
            dict(id=101, event="workflow_dispatch", status="completed", conclusion="success")]
        a = dict(complete=False,cooldownUntil=None,quotaUntil="2026-12-09T22:23:02Z",
                 tariffPagesCollected=[1,2],statusPagesCollected=[1],nextTariffPage=3,
                 nextStatusPage=2,tariffRowsStored=20,statusRowsStored=1,updatedAt="old")
        self.before=(dict(state="partial",generation="x"),dict(stateAfter=a,requestsSucceeded=5))
        self.after=(dict(state="partial",parentRunId=101,parentGeneration="x"),
                    dict(stateAfter=dict(a,updatedAt="new"), requestsAttempted=0,requestsSucceeded=0,
                         requests=[],plan=[],note="Waiting for REVE Retry-After or hourly quota"))
    def valid(self):
        return exact_quota_noop(102,101,runs=lambda:self.h,report=lambda r:self.after if r['id']==102 else self.before)
    def test_exact_native_noop(self):
        self.assertTrue(self.valid())
    def test_cannot_supersede_non_native_or_active(self):
        for k,v in [('event','workflow_dispatch'),('status','in_progress'),('conclusion','failure')]:
            before=self.h[0][k];self.h[0][k]=v
            self.assertFalse(self.valid())
            self.h[0][k]=before
    def test_noop_rejects_activity_quota_or_lineage_changes(self):
        for k,v in [('requestsAttempted',1),('requestsSucceeded',1),('note','429'),('requests',[{}])]:
            before=copy.deepcopy(self.after[1]);self.after[1][k]=v
            self.assertFalse(self.valid())
            self.after[1].clear();self.after[1].update(before)
        self.after[0]['parentGeneration']='other'
        self.assertFalse(self.valid())
        self.after[0]['parentGeneration']='x'
        for k,v in [('quotaUntil','earlier'),('nextTariffPage',2),('tariffPagesCollected',[1])]:
            before=self.after[1]['stateAfter'][k];self.after[1]['stateAfter'][k]=v
            self.assertFalse(self.valid())
            self.after[1]['stateAfter'][k]=before
    def test_bound_and_recheck(self):
        state=dict(run=102,decision="wait",state="partial",requestsSucceeded=0)
        obs=iter([dict(decision="active"),state]);s=[]
        self.assertEqual(timer_state(101,observe=lambda:next(obs),probe=lambda *x:x==(102,101),sleep=s.append),(state,102))
        self.assertEqual(s,[8])
        self.assertEqual(timer_state(101,observe=lambda:state,probe=lambda *_:False),(state,None))
        self.assertEqual(timer_state(101,observe=lambda:dict(decision="active"),sleep=lambda _:None,polls=2)[1],None)

if __name__ == '__main__':unittest.main()
