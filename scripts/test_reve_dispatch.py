import unittest
import copy
from datetime import datetime, timezone
from reve_dispatch import advance, allowed_context

def moment(h,m): return datetime(2026,12,8,h,m,tzinfo=timezone.utc)
def make_run(id=340,status="completed",conclusion="success"):
    return dict(id=id,status=status,conclusion=conclusion,created_at="2026-12-08T21:49:47Z")
def receipt(_):
    return (dict(state="partial"), dict(requestsSucceeded=5,stateAfter=dict(
      quotaUntil="2026-12-08T22:50:35Z",cooldownUntil=None,complete=False,
      tariffPagesCollected=[1],statusPagesCollected=[1])))

class DispatchTest(unittest.TestCase):
    def evaluate(self, collections, h=22,m=51,apply=True,report=receipt,call=None):
        it=iter(collections); calls=[]
        result=advance(apply=apply,runs=lambda:next(it),report=report,now=lambda:moment(h,m),
                       dispatch=call or (lambda:calls.append(True)))
        return result,calls
    def test_quota_gate(self):
        result,calls=self.evaluate([[make_run()]],m=50)
        self.assertEqual((result['decision'],calls),('wait',[]))
    def test_dry_run_never_dispatches(self):
        result,calls=self.evaluate([[make_run()]],apply=False)
        self.assertEqual((result['decision'],calls),('eligible',[]))
    def test_eligible_once(self):
        result,calls=self.evaluate([[make_run()],[make_run()]])
        self.assertEqual((result['decision'],calls),('dispatch_accepted',[True]))
    def test_new_run_stops_dispatch(self):
        for newer in [make_run(341,'queued',None),make_run(341)]:
            result,calls=self.evaluate([[make_run()],[newer,make_run()]])
            self.assertEqual((result['decision'],calls),('superseded',[]))
    def test_bad_receipt_stops_dispatch(self):
        def bad(_): raise ValueError("bad ZIP")
        with self.assertRaises(ValueError): self.evaluate([[make_run()]],report=bad)
    def test_transport_error_not_retried(self):
        calls=[]
        def bad(): calls.append(True); raise TimeoutError()
        with self.assertRaises(TimeoutError):
            self.evaluate([[make_run()],[make_run()]],call=bad)
        self.assertEqual(calls,[True])

class EventGateTest(unittest.TestCase):
    def setUp(self):
        self.env=dict(GITHUB_REPOSITORY="yass3705/tesla-charge-companion-data-lab",
                      GITHUB_REF="refs/heads/main",GITHUB_RUN_ATTEMPT="1",GITHUB_EVENT_NAME="workflow_run")
        self.event=dict(action="in_progress",repository=dict(id=1339783323),workflow_run=dict(
          workflow_id=425938005,head_branch="main",event="schedule",run_attempt=1,
          repository=dict(id=1339783323),head_repository=dict(id=1339783323)))
    def test_existing_schedule(self):
        self.assertTrue(allowed_context(dict(self.env,GITHUB_EVENT_NAME="schedule")))
    def test_only_the_repository_itself_may_start_it_directly(self):
        direct=dict(self.env,GITHUB_EVENT_NAME="workflow_dispatch")
        self.assertTrue(allowed_context(dict(direct,GITHUB_ACTOR_ID="41898282")))
        for env in (direct,dict(direct,GITHUB_ACTOR_ID="302232195"),dict(direct,GITHUB_ACTOR_ID="41898282",GITHUB_REF="refs/heads/x")):
            self.assertFalse(allowed_context(env))
    def test_trusted_scheduled_parent(self):
        self.assertTrue(allowed_context(self.env,self.event))
    def test_refuse_untrusted_event_or_attempt(self):
        for key,value in [('event','workflow_dispatch'),('head_branch','evil'),('workflow_id',11),
                          ('run_attempt',2),('head_repository',dict(id=2)),('repository',dict(id=2))]:
            payload=copy.deepcopy(self.event); payload["workflow_run"][key]=value
            self.assertFalse(allowed_context(self.env,payload))
        self.assertFalse(allowed_context(self.env,dict(self.event,action='completed')))
        self.assertFalse(allowed_context(self.env,dict(self.event,repository=dict(id=2))))
        self.assertFalse(allowed_context(dict(self.env,GITHUB_RUN_ATTEMPT="2"),self.event))
        self.assertFalse(allowed_context(self.env))
if __name__=="__main__": unittest.main()
