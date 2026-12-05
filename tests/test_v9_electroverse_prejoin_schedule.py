import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

# These cases exercise deferral without requiring any provider registry fixtures.
with patch("v9_rebuild.orchestrator.read_sources",return_value=[]):
    from scripts import v9_electroverse_scheduled as scheduled
    from scripts import v9_electroverse_admission as admission

class PrejoinSchedule(unittest.TestCase):
    def test_deferral_preserves_existing_tariff_history_and_never_admits_it(self):
        state={"pending":None, "baselineSource":"FR:electroverse_daily"}
        with TemporaryDirectory() as td:
            p=Path(td);before=p/"last";before.mkdir();(before/"marker").write_text("last-good")
            with patch.object(scheduled.hist,"validate",return_value=state), \
                 patch.object(scheduled,"provider_prejoin_cooldown",return_value="2026-12-06T01:00:00Z"), \
                 patch.object(scheduled,"tariff_step") as tariff:
                result,actual=scheduled.tariff_advance(p/"run","daily",previous=before)
                tariff.assert_not_called()
                self.assertEqual((result["status"],result["reason"],actual),("deferred","provider_prejoin_retry_after",state))
                self.assertEqual((p/"run/state/marker").read_text(),"last-good")
                self.assertEqual(admission.admit(p/"admission","daily",p/"run/state",result),{})
                self.assertEqual(json.loads((p/"admission/admission.json").read_text())["producerStatus"],"deferred")

    def test_only_future_source_cooldown_defers(self):
        with TemporaryDirectory() as td:
            p=Path(td);d=p/"data/electroverse/inventory";d.mkdir(parents=True)
            data={"scope":"provider_evse_detail_before_irve","providerCooldownUntil":"2026-12-06T01:00:00Z","publication":False}
            (d/"france-prejoin-details.json").write_text(json.dumps(data))
            with patch.object(scheduled,"validate_baseline",return_value=("daily",p,"sha")):
                self.assertEqual(scheduled.provider_prejoin_cooldown(p,datetime(2026,12,5,tzinfo=timezone.utc)),data["providerCooldownUntil"])
                self.assertIsNone(scheduled.provider_prejoin_cooldown(p,datetime(2026,12,6,2,tzinfo=timezone.utc)))

if __name__=="__main__":unittest.main()
