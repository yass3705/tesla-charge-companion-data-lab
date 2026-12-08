import unittest
from datetime import datetime, timezone
from reve_dispatch import advance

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

if __name__=="__main__": unittest.main()
