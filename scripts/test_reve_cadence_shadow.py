import copy
import unittest
from datetime import datetime, timezone
from reve_cadence_shadow import decide

RUN={'id':42,'status':'completed','conclusion':'success','created_at':'2026-12-08T17:24:56Z'}
REC={'state':'partial'}
REPORT={'requestsSucceeded':5,'stateAfter':{'complete':False,'quotaUntil':'2026-12-08T18:26:06.568037Z',
   'cooldownUntil':None,'tariffPagesCollected':[1,2,3],'statusPagesCollected':[1,2]}}


class TestGuard(unittest.TestCase):
    def decision(self, now='18:27:00', run=None, receipt=None, report=None):
        return decide([run or RUN],datetime.fromisoformat('2026-12-08T'+now).replace(tzinfo=timezone.utc),
                      lambda r: (receipt or REC, report or REPORT))['decision']
    def test_exact_quota_bound(self):
        self.assertEqual(self.decision('18:26:06.568036'),'wait')
        self.assertEqual(self.decision('18:26:06.568037'),'eligible')
    def test_cooldown(self):
        r=copy.deepcopy(REPORT); r['stateAfter']['cooldownUntil']='2026-12-08T19:00:00Z'
        self.assertEqual(self.decision(report=r),'wait')
    def test_active(self):
        for state in ('queued','in_progress','pending','requested','waiting'):
            self.assertEqual(self.decision(run=dict(RUN,status=state)),'active')
    def test_failure_not_relaunched(self):
        self.assertEqual(self.decision(run=dict(RUN,conclusion='failure')),'blocked')
        self.assertEqual(self.decision(receipt={'state':'supplier_error'}),'blocked')
    def test_completion_not_false_renewal(self):
        r=copy.deepcopy(REPORT); r['stateAfter']['complete']=True
        self.assertEqual(self.decision(receipt={'state':'complete'},report=r),'complete_requires_new_cycle')
    def test_reconciles_verified_contraction_without_relaunch(self):
        r=copy.deepcopy(REPORT)
        r['stateAfter'].update(nextStatusPage=450,statusTotalPages=450,statusPagesCollected=list(range(1,450)))
        r.update(requestsAttempted=1,requests=[{"page":450,"stream":"status","status":200,
            "error":"empty page before known end","headers":{"total-pages":"449","total-count":"44891"}}])
        self.assertEqual(self.decision(run=dict(RUN,conclusion="failure"),receipt={"state":"supplier_error"},report=r),
                         "coverage_reconciliation_required")
        r['requests'][0]['headers']['total-pages']='450'
        self.assertEqual(self.decision(run=dict(RUN,conclusion="failure"),receipt={"state":"supplier_error"},report=r),
                         "blocked")
    def test_partial_hold_is_not_a_relaunch(self):
        r=copy.deepcopy(REPORT); r['stateAfter']['reconciliationRequired']=True
        self.assertEqual(self.decision(report=r),'coverage_reconciliation_required')
    def test_missing_quota(self):
        r=copy.deepcopy(REPORT); r['stateAfter']['quotaUntil']=None
        with self.assertRaises(ValueError): self.decision(report=r)
    def test_missing_checkpoint(self):
        with self.assertRaises(ValueError):
            decide([],datetime.now(timezone.utc),lambda _: (REC,REPORT))

if __name__=='__main__': unittest.main()
