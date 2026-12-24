"""Test the handoff guard and event policy without GitHub writes or supplier calls."""
import unittest
from copy import deepcopy
from datetime import datetime
from unittest.mock import patch
from reve_dispatch import allowed_context
from reve_wait_seed import seed_wait, first_timer, complete, arm_after

def fixture():
    state=dict(decision="wait", state="partial", run=12, requestsSucceeded=5,
               eligibleAt="2026-12-10T11:51:45+00:00")
    row=dict(id=12,created_at="2026-12-10T10:50:56Z")
    kwargs=dict(now=lambda:datetime.fromisoformat("2026-12-10T11:41:10+00:00"),
        exact_parent=lambda parent:[row], current_state=lambda:dict(state),
        history_ok=lambda r:True, ensure_timer=lambda:None, advanced_from=lambda p:12,
        report=lambda r:(dict(parentRunId=11), {}))
    return state, row, kwargs

class SeedTest(unittest.TestCase):
    def test_seed_exactly_one(self):
        state,row,kwargs=fixture()
        seen=[]
        self.assertEqual(seed_wait(state,seed=seen.append,**kwargs),"timer_requested")
        self.assertEqual(seen,[12])
    def test_cooldown_does_not_arm(self):
        state,row,kwargs=fixture()
        state["eligibleAt"]="2026-12-10T12:50:00+00:00"
        self.assertEqual(seed_wait(state,seed=self.fail,**kwargs),"provider_wait_exceeds_timer")
    def test_no_progress_cannot_seed(self):
        state,row,kwargs=fixture()
        kwargs["advanced_from"]=lambda p:None
        self.assertEqual(seed_wait(state,seed=self.fail,**kwargs),"no_verified_page_advance")
    def test_active_timer_or_accepted_history_blocks(self):
        state,row,kwargs=fixture()
        kwargs["history_ok"]=lambda r:False
        self.assertEqual(seed_wait(state,seed=self.fail,**kwargs),"timer_already_present")
    def test_state_changes_are_not_dispatched(self):
        state,row,kwargs=fixture()
        kwargs["current_state"]=lambda:{}
        self.assertEqual(seed_wait(state,seed=self.fail,**kwargs),"state_changed")
    def test_timer_appears_at_final_read(self):
        state,row,kwargs=fixture()
        answer=iter([True,False])
        kwargs["history_ok"]=lambda r:next(answer)
        self.assertEqual(seed_wait(state,seed=self.fail,**kwargs),"state_changed")
    def test_uncertain_acceptance_not_retried(self):
        state,row,kwargs=fixture()
        seen=[]
        def fail(parent):
            seen.append(parent)
            raise TimeoutError()
        with self.assertRaises(TimeoutError): seed_wait(state,seed=fail,**kwargs)
        self.assertEqual(seen,[12])
    def test_duplicate_destination_denied_even_if_older_finished(self):
        def row(i):
            return dict(id=i,run_number=i,display_title="REVE timer after #12", status="completed")
        with patch("reve_wait_seed.timers",return_value=[row(4),row(3)]):
            self.assertTrue(first_timer(dict(id=12),3))
            self.assertFalse(first_timer(dict(id=12),4))
            self.assertFalse(first_timer(dict(id=12),5))
    def test_incomplete_listing_refused(self):
        with patch("reve_wait_seed.payload",return_value=dict(total_count=1,workflow_runs=[])):
            with self.assertRaises(ValueError): complete("mock",pause=lambda _:None)
    def test_listing_that_settles_is_read_again(self):
        good=dict(total_count=1,workflow_runs=[dict(id=1)])
        answers=iter([dict(total_count=2,workflow_runs=[dict(id=1)]),good]);waits=[]
        self.assertEqual(complete("mock",read=lambda _:next(answers),pause=waits.append),[dict(id=1)])
        self.assertEqual(waits,[4])
        reads=[]
        with self.assertRaises(ValueError):
            complete("mock",read=lambda p:reads.append(p) or dict(total_count=2,workflow_runs=[dict(id=1)]),pause=lambda _:None)
        self.assertEqual(len(reads),3)
    def test_only_exact_completion_can_wake(self):
        env=dict(GITHUB_REPOSITORY="yass3705/tesla-charge-companion-data-lab",
            GITHUB_REF="refs/heads/main",GITHUB_RUN_ATTEMPT="1",GITHUB_EVENT_NAME="workflow_run")
        repo=dict(id=1339783323)
        event=dict(action="completed",repository=repo,workflow_run=dict(workflow_id=425938005,
            head_branch="main",event="workflow_dispatch",run_attempt=1,repository=repo,head_repository=repo,
            display_title="V9 REVE bounded stream",conclusion="success"))
        self.assertTrue(allowed_context(env,event))
        for key,value in [("display_title","V9 Electroverse renewal"),("conclusion","failure"),("head_repository",dict(id=123)),("run_attempt",2)]:
            copy=deepcopy(event)
            copy["workflow_run"][key]=value
            self.assertFalse(allowed_context(env,copy))
    def test_bootstrap_exact_main_push(self):
        env=dict(GITHUB_REPOSITORY="yass3705/tesla-charge-companion-data-lab",
            GITHUB_REF="refs/heads/main",GITHUB_RUN_ATTEMPT="1",GITHUB_EVENT_NAME="push",GITHUB_SHA="exact")
        event=dict(ref="refs/heads/main",after="exact",deleted=False,repository=dict(id=1339783323))
        self.assertTrue(allowed_context(env,event))
        self.assertFalse(allowed_context(env,dict(event,after="stale")))
        self.assertFalse(allowed_context(env,dict(event,deleted=True)))
class FollowTest(unittest.TestCase):
    def test_find_verified_child_and_arm_once(self):
        observations=iter([None,None,12])
        state=dict(run=12,decision="wait")
        armed=[]
        self.assertEqual(arm_after(11,find=lambda _:next(observations),observe=lambda:state,
             arm=lambda current:armed.append(current) or "timer_requested",pause=lambda _:None),"timer_requested")
        self.assertEqual(armed,[state])
    def test_current_child_changed(self):
        result=arm_after(11,find=lambda _:12,observe=lambda:dict(run=13,decision="wait"),arm=self.fail)
        self.assertEqual(result,"new_state_not_waiting")
    def test_expends_read_budget_without_retrying_dispatch(self):
        result=arm_after(11,find=lambda _:None,observe=self.fail,arm=self.fail,pause=lambda _:None,attempts=2)
        self.assertEqual(result,"new_checkpoint_not_verified_yet")
if __name__=="__main__": unittest.main()
