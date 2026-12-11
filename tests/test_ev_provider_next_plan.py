import copy
import unittest
from scripts.ev_provider_next_plan import check_receipt

class CheckpointsAreFailClosed(unittest.TestCase):
    def setUp(self):
        self.plan={"chunks":[{"tile":"9/1/1", "siteIds":[str(i) for i in range(200)]}]}
        self.proof={"requested":200,"verified":190,"pending":10,"realCalls":40,"attempts":
                    [{"attempted":5,"verified":5 if i<38 else 0,"status":200} for i in range(40)],
                    "halt":None,"resumeNotBeforeUtc":None,"publication":False}

    def test_exact_progress_with_pending_sites(self):
        check_receipt(self.proof,self.plan)

    def test_no_retry_after_or_halt_override(self):
        for k,v in [("halt","provider_wait"),("resumeNotBeforeUtc","2026-12-12T10:00:00Z"),("publication",True)]:
            with self.subTest(field=k),self.assertRaisesRegex(ValueError,"parent_paused_or_published"):
                check_receipt({**self.proof,k:v},self.plan)

    def test_declines_any_non_200_status_even_if_totals_match(self):
        for status in (0,429,503):
            with self.subTest(status=status),self.assertRaisesRegex(ValueError,"parent_transport_or_budget"):
                proof=copy.deepcopy(self.proof)
                proof["attempts"][0]["status"]=status
                check_receipt(proof,self.plan)

    def test_declines_missing_or_duplicate_plan_sites(self):
        plan=copy.deepcopy(self.plan)
        plan["chunks"][0]["siteIds"][1]="0"
        with self.assertRaisesRegex(ValueError,"parent_plan_mismatch"):
            check_receipt(self.proof,plan)

    def test_declines_missing_attempts_and_missing_progress(self):
        with self.assertRaisesRegex(ValueError,"parent_transport_or_budget"):
            check_receipt({**self.proof,"realCalls":41},self.plan)
        with self.assertRaisesRegex(ValueError,"parent_nonprogress"):
            check_receipt({**self.proof,"verified":0,"pending":200},self.plan)

    def test_declines_bad_sum(self):
        proof=copy.deepcopy(self.proof)
        proof["attempts"][0]["verified"]=1
        with self.assertRaisesRegex(ValueError,"parent_batch_mismatch"):
            check_receipt(proof,self.plan)
