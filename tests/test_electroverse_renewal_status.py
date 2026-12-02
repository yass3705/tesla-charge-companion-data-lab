from pathlib import Path
import tempfile
import unittest

from scripts.audit_electroverse_g5_real_matching import read_status_evidence


class OptionalStatusTest(unittest.TestCase):
    def test_explicit_missing_status_requires_consistent_generation(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            gate = {"statusGate":{"statusEvidenceIssue":"snapshot_missing","statusEvidenceSha256":None}}
            proof = {"optionalStatus":"optional_status_missing","statusArtifact":None}
            self.assertEqual(read_status_evidence(folder,gate,proof),({},None))
            with self.assertRaises(ValueError):
                read_status_evidence(folder,gate,{**proof,"statusArtifact":123})
            with self.assertRaises(ValueError):
                read_status_evidence(folder,{"statusGate":{}},proof)
            with self.assertRaises(FileNotFoundError):
                read_status_evidence(folder,gate,None)
            (folder/"manifest.json").write_text("{}")
            with self.assertRaises(ValueError):
                read_status_evidence(folder,gate,proof)
