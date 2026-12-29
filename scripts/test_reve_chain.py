import unittest
from unittest.mock import patch
from reve_chain import valid_timer, advancing, bound_runs, seed_parent, successor, rearm_after, handoff, eligible_inherited_wait, main, CollectionQueueUnavailable

class ChainTests(unittest.TestCase):
    def test_timer_missing_or_changed_fails_closed(self):
        self.assertFalse(valid_timer(None))
        self.assertFalse(valid_timer({"protection_rules": []}))
        for minute in [5, 60, 61, 63]:
            self.assertFalse(valid_timer({"protection_rules": [{"type": "wait_timer", "wait_timer": minute}]}))
        self.assertTrue(valid_timer({"protection_rules": [{"type": "wait_timer", "wait_timer": 62}]}))

    def test_only_real_progress_arms(self):
        state = {"run": 99, "decision": "wait", "state": "partial", "requestsSucceeded": 5}
        self.assertTrue(advancing(state, 99))
        self.assertTrue(advancing(dict(state, decision="eligible"), 99))
        self.assertFalse(advancing(dict(state, requestsSucceeded=0), 99))
        self.assertFalse(advancing(dict(state, state="quota"), 99))
        self.assertFalse(advancing(dict(state, decision="blocked"), 99))
        self.assertFalse(advancing(state, 100))

    def test_parent_changes_between_checks(self):
        with patch("reve_chain.payload", return_value={"total_count": 0, "workflow_runs": []}), patch("reve_chain.visible_runs", side_effect=[[{"id": 99}], [{"id": 100}]]):
            self.assertEqual(bound_runs(99), [{"id": 99}])
            with self.assertRaises(ValueError):
                bound_runs(99)

    def test_operator_seed_is_exact(self):
        e = {"repository": {"id": 1339783323}, "inputs": {"expected_parent": "99"}}
        self.assertEqual(seed_parent("302232195", e), 99)
        self.assertEqual(seed_parent("41898282", e), 99)
        self.assertIsNone(seed_parent("1", e))
        self.assertIsNone(seed_parent("302232195", dict(e, inputs={"expected_parent": "-1"})))

    def test_unrelated_collection_does_not_block_reve(self):
        q = {"total_count": 1, "workflow_runs": [{"id": 77, "display_title": "V9 Electroverse renewal"}]}
        with patch("reve_chain.payload", return_value=q), patch("reve_chain.visible_runs", return_value=[{"id": 99}]):
            self.assertEqual(bound_runs(99), [{"id": 99}])

    def test_queue_must_be_exhaustive_and_clear(self):
        for q in ({"total_count": 1, "workflow_runs": []},
                  {"total_count": 1, "workflow_runs": [{"id": 77}]}):
            with patch("reve_chain.payload", return_value=q):
                with self.assertRaises(ValueError):
                    bound_runs(99)

    def test_eligible_inherited_wait_and_negative_controls(self):
        from datetime import datetime, timezone
        from reve_chain import eligible_inherited_wait
        old = {"id": 99, "status": "completed", "conclusion": "success"}
        new = dict(old, id=100)
        state = {"complete": False, "quotaUntil": "2026-12-23T18:25:20Z",
                 "tariffPagesCollected": [1], "statusPagesCollected": [1]}
        r0 = {"generation": "before", "state": "partial", "cycleId": 10}
        r1 = {"generation": "after", "state": "partial", "cycleId": 10,
              "parentRunId": 99, "parentGeneration": "before"}
        stores = {"tariffs": "aaa", "status": "bbb"}
        l0 = {"requestsSucceeded": 5, "stateAfter": state, "_verifiedStoreDigests": stores}
        l1 = {"requestsSucceeded": 0, "requestsAttempted": 0, "requests": [],
              "mode": "collect", "note": "Waiting for REVE Retry-After or hourly quota",
              "stateAfter": dict(state), "_verifiedStoreDigests": dict(stores)}
        rows = [new, old]
        def get(r):
            return (r1, l1) if r is new else (r0, l0)
        def run(hour=19):
            return eligible_inherited_wait(99, runs=lambda: rows, report=get,
                now=lambda: datetime(2026, 12, 23, hour, 0, tzinfo=timezone.utc))
        # Isolate the exceptional route from the unrelated cycle transition decision.
        with patch("reve_cycle_lifecycle.decision", return_value="continue"):
            self.assertEqual(run(), 100)
            self.assertIsNone(run(18))
            with patch.dict(r1, {"parentGeneration": "wrong"}):
                self.assertIsNone(run())
            with patch.dict(l1, {"_verifiedStoreDigests": {"tariffs": "other", "status": "bbb"}}):
                self.assertIsNone(run())
            with patch.dict(l1, {"stateAfter": dict(state, tariffPagesCollected=[1, 2])}):
                self.assertIsNone(run())
            with patch.dict(new, {"status": "in_progress"}):
                self.assertIsNone(run())
            with patch.dict(l1, {"requestsAttempted": 1}):
                self.assertIsNone(run())

    def test_old_timer_inherits_only_verified_eligible_wait(self):
        with patch("reve_chain.state_now", return_value={"run": 100, "decision": "eligible"}), \
             patch("reve_chain.live_parent", return_value=99), patch("reve_chain.require_timer"), \
             patch("reve_chain.eligible_inherited_wait", return_value=100), \
             patch("reve_chain.handoff", return_value={"decision": "rearm_accepted"}) as hand, \
             patch("reve_chain.rearm_after") as rearm:
            main("dispatch")
            hand.assert_called_once_with(100)
            rearm.assert_not_called()
        with patch("reve_chain.state_now", return_value={"run": 100, "decision": "wait"}), \
             patch("reve_chain.live_parent", return_value=99), patch("reve_chain.require_timer"), \
             patch("reve_chain.eligible_inherited_wait", return_value=None), \
             patch("reve_chain.handoff") as hand, \
             patch("reve_chain.rearm_after", return_value={"decision": "rearm_unverified"}) as rearm:
            main("dispatch")
            hand.assert_not_called()
            rearm.assert_called_once_with(99, polls=12)

    def test_exact_advancing_successor(self):
        old = {"id": 99, "status": "completed", "conclusion": "success"}
        new = dict(old, id=100)
        rc = {"state": "partial", "parentRunId": 99, "parentGeneration": "same"}
        summary = {"complete": False, "tariffPagesCollected": [1], "statusPagesCollected": [1]}
        before = {"generation": "same"}, {"stateAfter": summary}
        log = {"requestsSucceeded": 1, "stateAfter": dict(summary, tariffPagesCollected=[1, 2])}
        def verify(r):
            return (rc, log) if r is new else before
        read = lambda: [new, old]
        self.assertEqual(successor(99, runs=read, report=verify), 100)
        for key, value in (("parentRunId", 98), ("parentGeneration", "other"), ("state", "quota")):
            with patch.dict(rc, {key: value}):
                self.assertIsNone(successor(99, runs=read, report=verify))
        with patch.dict(log, {"requestsSucceeded": 0}):
            self.assertIsNone(successor(99, runs=read, report=verify))
        with patch.dict(log, {"stateAfter": dict(summary, tariffPagesCollected=[2, 3])}):
            self.assertIsNone(successor(99, runs=read, report=verify))
        with patch.dict(log, {"stateAfter": summary}):
            self.assertIsNone(successor(99, runs=read, report=verify))
        with patch.dict(new, {"status": "in_progress"}):
            self.assertIsNone(successor(99, runs=read, report=verify))

    def test_successor_through_a_reading_that_found_the_quota_closed(self):
        # 29 December 2026: a scheduled reading without any call stood between the timer's parent and its child.
        old, idle, new = ({"id": i, "status": "completed", "conclusion": "success"} for i in (99, 100, 101))
        state = {"complete": False, "tariffPagesCollected": [1], "statusPagesCollected": [1]}
        stores = {"tariffs": "aaa", "status": "bbb"}
        r0 = {"generation": "g0", "state": "partial", "cycleId": 10}
        r1 = {"generation": "g1", "state": "partial", "cycleId": 10, "parentRunId": 99, "parentGeneration": "g0"}
        r2 = {"generation": "g2", "state": "partial", "cycleId": 10, "parentRunId": 100, "parentGeneration": "g1"}
        l1 = {"requestsSucceeded": 0, "requestsAttempted": 0, "requests": [], "mode": "collect",
              "note": "Waiting for REVE Retry-After or hourly quota", "stateAfter": dict(state), "_verifiedStoreDigests": dict(stores)}
        l2 = {"requestsSucceeded": 5, "stateAfter": dict(state, tariffPagesCollected=[1, 2])}
        proof = {99: (r0, {"requestsSucceeded": 5, "stateAfter": state, "_verifiedStoreDigests": stores}), 100: (r1, l1), 101: (r2, l2)}
        find = lambda: successor(99, runs=lambda: [new, idle, old], report=lambda r: proof[r["id"]])
        self.assertEqual(find(), 101)
        for row, key, value in ((r2, "parentGeneration", "other"), (r1, "parentGeneration", "other"), (r1, "parentRunId", 98),
                                (l1, "requestsAttempted", 1), (l1, "_verifiedStoreDigests", {"tariffs": "x", "status": "bbb"}),
                                (idle, "status", "in_progress")):
            with self.subTest(key=key), patch.dict(row, {key: value}):
                self.assertIsNone(find())

    def test_cycle_boundary(self):
        from reve_cycle_lifecycle import START_PARENT, START_GENERATION
        after = {"id": 123, "status": "completed", "conclusion": "success"}
        previous = {"id": START_PARENT, "status": "completed", "conclusion": "failure"}
        r = {"cycleId": 123, "state": "partial", "parentRunId": START_PARENT, "parentGeneration": START_GENERATION}
        old = {"generation": START_GENERATION, "state":"supplier_error"}
        log = {"requestsSucceeded": 2, "requestsAttempted": 2,
               "requests":[{"page":1,"stream":"tariffs","status":200},{"page":1,"stream":"status","status":200}],
               "stateAfter":{"complete":False,"tariffPagesCollected":[1],"statusPagesCollected":[1]}}
        older = {"stateAfter":{"complete":False,"tariffPagesCollected":[1,2],"statusPagesCollected":[1,2]}}
        def invoke():
            return successor(previous["id"], runs=lambda:[after,previous],
                             report=lambda row:(r,log) if row is after else (old,older))
        self.assertEqual(invoke(), 123)
        log["requests"][1]["page"] = 2
        self.assertIsNone(invoke())
        log["requests"][1]["page"] = 1
        previous["id"] = r["parentRunId"] = 11
        self.assertIsNone(invoke())

    def test_rearm_waits_then_dispatches_once(self):
        calls, pauses = [], []
        candidates = iter((None, None, 100))
        got = rearm_after(99, polls=3, find=lambda _: next(candidates),
                          sleep=pauses.append, rearm=calls.append)
        self.assertEqual(got, {"decision": "rearm_accepted", "parent": 99, "child": 100})
        self.assertEqual((calls, pauses), ([100], [8, 8]))

    def test_rearm_fails_closed_without_a_verified_child(self):
        calls = []
        got = rearm_after(99, polls=2, find=lambda _: None, sleep=lambda _: None, rearm=calls.append)
        self.assertEqual(got["decision"], "rearm_unverified")
        self.assertEqual(calls, [])

    def test_rearm_does_not_repeat_an_ambiguous_request(self):
        attempts = []
        def ambiguous(child):
            attempts.append(child)
            raise TimeoutError()
        with self.assertRaises(TimeoutError):
            rearm_after(99, polls=3, find=lambda _: 100, rearm=ambiguous)
        self.assertEqual(attempts, [100])

    def test_handoff_rechecks_transient_queue_then_dispatches_once(self):
        calls, pauses = [], []
        outcomes = iter((False, True))
        def queue(_):
            if not next(outcomes):
                raise CollectionQueueUnavailable("queued")
            return [{"id": 99}]
        def run(*, apply, runs, dispatch):
            self.assertTrue(apply)
            runs()
            dispatch()
            return {"decision": "dispatch_accepted"}
        result = handoff(99, run=run, queue=queue, dispatch=lambda: calls.append(99),
                         follow=lambda n, **_: {"parent": n}, emit=lambda _: None, sleep=pauses.append)
        self.assertEqual((result, calls, pauses), ({"parent":99}, [99], [8]))

    def test_handoff_preserves_closed_guard_and_observes_only(self):
        def queue(_):
            raise CollectionQueueUnavailable("waiting")
        def run(*, apply, runs, dispatch):
            runs()
            self.fail("uncertain queue must not dispatch")
        observed = []
        def follow(n, **kwargs):
            observed.append((n, kwargs["polls"]))
            return {"decision":"rearm_unverified"}
        r=handoff(99,polls=2,run=run,queue=queue,follow=follow,emit=lambda _:None,sleep=lambda _:None)
        self.assertEqual((r["decision"],observed), ("rearm_unverified",[(99,8)]))

    def test_handoff_never_retries_uncertain_dispatch(self):
        calls=[]
        def run(**_):
            calls.append(1)
            raise TimeoutError()
        with self.assertRaises(TimeoutError):
            handoff(99,run=run,sleep=lambda _:None)
        self.assertEqual(calls,[1])

if __name__ == "__main__":
    unittest.main()
