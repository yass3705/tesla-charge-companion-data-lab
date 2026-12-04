"""These historical dispositions cannot be widened or promoted by the G2 gate."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from scripts.v9_g2_handoff_resolution import ATLANTE, EVIDENCE, OVERLAY, PINS, resolve

ROOT = Path(__file__).resolve().parents[1]
SOURCES = json.loads((ROOT / "v9_rebuild/sources.json").read_bytes())["sources"]


class HandoffResolutionTests(unittest.TestCase):
    def test_exact_technical_vs_accepted_scopes(self):
        rows = resolve(ROOT, SOURCES)
        self.assertEqual(len(rows), 9)
        self.assertEqual(sum(r["disposition"] == "accepted_nonblocking_exception" for r in rows.values()), 7)
        self.assertEqual(rows[ATLANTE]["artifactIds"], [15327712265, 15315842005])
        self.assertEqual(rows[OVERLAY]["artifactIds"], [15283152726])
        self.assertTrue(all(r["freshAcquisition"] is False for r in rows.values()))
        self.assertIn("not asserted zero", rows["FR:shell_recharge_official"]["scope"])

    def test_no_resolution_for_other_sources(self):
        rows = resolve(ROOT, SOURCES + [{"id": "FR:not_reviewed", "github_handoff": "unverified"}])
        self.assertNotIn("FR:not_reviewed", rows)

    def test_reject_changed_overlay_claim(self):
        sources = deepcopy(SOURCES)
        next(s for s in sources if s["id"] == OVERLAY)["github_handoff"] = "verified_source_job_1_2"
        with self.assertRaisesRegex(ValueError, "exact archived Electroverse"):
            resolve(ROOT, sources)

    def test_reject_rewritten_approval(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in PINS:
                target = root / EVIDENCE / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / EVIDENCE / name).read_bytes())
            proof = root / EVIDENCE / "g2-final-four-user-dispositions.json"
            proof.write_bytes(proof.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "evidence pin changed"):
                resolve(root, SOURCES)
