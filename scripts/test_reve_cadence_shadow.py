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
    def outage(self, hour, status=504, **receipt):
        """A reading stopped by the server at 17:25, whose receipt a second run handed on at 19:53."""
        report=copy.deepcopy(REPORT); report['stateAfter']['nextTariffPage']=4
        report.update(mode='collect',integrationStatus='PRE_INTEGRATION_ONLY',stoppedAfterError=True,hardRequestLimit=5,
            requestsAttempted=1,requestsSucceeded=0,generatedAt='2026-12-08T17:25:13Z',requests=[{'stream':'tariffs','page':4,
            'endpoint':'/connectors/tariffs','status':status,'headers':{},'error':{'transportExitCode':0}}])
        failed=dict(RUN,conclusion='failure'); copied=dict(failed,id=43,created_at='2026-12-08T19:53:00Z')
        receipts={42:{'runId':42,'parentRunId':41,'generation':'b','parentGeneration':'a','state':'supplier_error','published':False,**receipt},
                  43:{'runId':43,'parentRunId':42,'generation':'b','parentGeneration':'b','state':'supplier_error','published':False}}
        return decide([copied,failed],datetime(2026,12,8,hour,0,tzinfo=timezone.utc),lambda r:(receipts[r['id']],report))
    def test_an_outage_is_relaunched_a_few_times_further_and_further_apart(self):
        first=self.outage(20)
        self.assertEqual((first['decision'],first['run'],first['retryOf'],first['failedPage']),('eligible',43,42,4))
        self.assertEqual(self.outage(20,retryOf=40,retries=1)['decision'],'wait_transient_retry')
        self.assertEqual(self.outage(21,retryOf=40,retries=1)['decision'],'eligible')
        self.assertEqual(self.outage(23,retryOf=40,retries=2)['decision'],'wait_transient_retry')
        last=self.outage(23,retryOf=40,retries=3)
        self.assertEqual((last['decision'],last['cause']['status']),('blocked',504))
    def test_a_refusal_is_never_relaunched(self):
        for status in (401,403,429,400):
            self.assertEqual(self.outage(23,status)['decision'],'blocked')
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
    def test_scheduled_sibling_failure_requires_exact_successful_reve_steps(self):
        from reve_cadence_shadow import TITLE, WORKFLOW, reve_job_succeeded
        run = dict(RUN, conclusion="failure", event="schedule", display_title=TITLE, head_branch="main",
                   workflow_id=WORKFLOW, run_attempt=1, repository={"id":1339783323})
        jobs = [{"id":1,"name":"reve","conclusion":"success","status":"completed","steps":[
                   dict(name=n,status="completed",conclusion="success") for n in
                   ("Install and test the pinned REVE diagnostic","Advance only verified REVE pages",
                    "Preserve verified generation for resumption")]},
                {"id":2,"name":"prepare-import-inputs","conclusion":"failure","status":"completed"}]
        get = lambda path: {"total_count":2,"jobs":jobs} if path == "actions/runs/42/attempts/1/jobs?per_page=100" else None
        self.assertTrue(reve_job_succeeded(run, get))
        jobs[0]["steps"][1]["conclusion"]="failure"
        self.assertFalse(reve_job_succeeded(run, get))
        jobs[0]["steps"][1]["conclusion"]="success"
        jobs[1]["name"]="another-failed-job"
        self.assertFalse(reve_job_succeeded(run, get))

    def test_zero_call_checkpoint_inherits_provider_deadline_only_with_proven_parent(self):
        current = dict(RUN, id=43, created_at="2026-12-08T17:35:00Z", conclusion="failure")
        previous = dict(RUN)
        receipt = {"state":"partial","cycleId":40,"parentRunId":42,"parentGeneration":"parent"}
        stores = {"tariffs":"a","status":"b"}
        prior_report = copy.deepcopy(REPORT)
        prior_report["_verifiedStoreDigests"] = stores
        no_call = copy.deepcopy(prior_report)
        no_call.update(mode="collect", note="Waiting for REVE Retry-After or hourly quota",
                       requests=[],requestsAttempted=0,requestsSucceeded=0)
        def run():
            return decide([current,previous], datetime.fromisoformat("2026-12-08T18:27:00+00:00"),
                          lambda r:(receipt,no_call) if r is current else ({"state":"partial","generation":"parent","cycleId":40},prior_report),
                          job_ok=lambda r:True)
        result=run()
        self.assertEqual((result["decision"],result["requestsSucceeded"]),("eligible",0))
        no_call["stateAfter"]["nextStatusPage"]=3
        self.assertEqual(run()["decision"],"blocked")

    def test_missing_checkpoint(self):
        with self.assertRaises(ValueError):
            decide([],datetime.now(timezone.utc),lambda _: (REC,REPORT))

if __name__=='__main__': unittest.main()
