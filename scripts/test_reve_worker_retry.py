"""The patched worker after a server outage, without any network.

python3 scripts/test_reve_worker_retry.py  (Data Lab clone that holds the pinned commit)
"""
from datetime import datetime, timedelta, timezone
import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

LAB = Path(__file__).resolve().parents[1]
PINNED = "9695cb6a10f5ade872716a04439d3f4e643e9c28"
NOW = datetime.now(timezone.utc)
iso = lambda d: d.isoformat().replace("+00:00", "Z")


class Worker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.root = Path(cls.folder.name) / "lab"
        wanted = ("scripts", "v9_rebuild", "config", "sources", "data/v9")
        names = subprocess.check_output(["git", "ls-tree", "--name-only", PINNED], cwd=LAB, text=True).split()
        raw = subprocess.check_output(["git", "archive", PINNED, *[n for n in wanted if n in names]], cwd=LAB)
        cls.root.mkdir()
        subprocess.run(["tar", "-x"], input=raw, cwd=cls.root, check=True)
        subprocess.run(["git", "apply", str(LAB / "scripts/reve_validation_diagnostic.patch")], cwd=cls.root, check=True)
        for name in ("reve_cycle_lifecycle.py", "reve_transient_retry.py"):
            shutil.copy(LAB / "scripts" / name, cls.root / "scripts")
        sys.path[:0] = [str(cls.root), str(cls.root / "scripts")]
        cls.worker = importlib.import_module("scheduled_v9_reve")
        cls.collector = importlib.import_module("scripts.reve_es_stream_collect")

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def checkpoint(self, target, page, requests, at):
        c, w = self.collector, self.worker
        state = c.default_state()
        rows = {f"c{i}": {"connector_id": f"c{i}"} for i in range(page - 1)}
        state.update(nextTariffPage=page, tariffTotalPages=9, tariffTotalCount=900, tariffRowsStored=len(rows),
                     tariffPagesCollected=list(range(1, page)), quotaUntil=iso(at + timedelta(hours=1)))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / w.FILES[0]).write_text(json.dumps(state))
            c.save_gzip(root / w.FILES[1], rows)
            c.save_gzip(root / w.FILES[2], {})
            bad = [r for r in requests if "error" in r]
            (root / w.FILES[3]).write_text(json.dumps({
                "mode": "collect", "integrationStatus": "PRE_INTEGRATION_ONLY", "stoppedAfterError": bool(bad), "generatedAt": iso(at),
                "hardRequestLimit": 5, "requestsAttempted": len(requests), "requestsSucceeded": len(requests) - len(bad),
                "requests": requests, "stateAfter": state}))
            w.save_checkpoint(root, target)
        return json.loads((target / "current.json").read_bytes())["generation"]

    def outage(self, page, status=504):
        return {"stream": "tariffs", "page": page, "endpoint": "/connectors/tariffs", "status": status, "headers": {},
                "error": {"transportExitCode": 0, "stderrPreview": "", "bodyPreview": ""}}

    def execution(self, number, folder, at, conclusion="failure", **receipt):
        """One finished run on the fake GitHub, with its archive."""
        w = self.worker
        run = {"id": number, "run_number": number, "display_title": w.TITLE, "status": "completed", "event": "schedule", "workflow_id": w.WORKFLOW,
               "head_branch": "main", "repository": {"full_name": w.REPO}, "head_sha": "a" * 40, "run_attempt": 1,
               "conclusion": conclusion, "created_at": iso(at), "updated_at": iso(at)}
        generation = json.loads((folder / "current.json").read_bytes())["generation"]
        note = {"source": w.ID, "runId": number, "head": "a" * 40, "cycleId": 5, "generation": generation, "published": False, **receipt}
        body = io.BytesIO()
        with zipfile.ZipFile(body, "w") as z:
            z.writestr("receipt.json", json.dumps(note))
            z.writestr("current.json", (folder / "current.json").read_bytes())
            for name in w.FILES:
                z.writestr(f"generations/{generation}/{name}", (folder / "generations" / generation / name).read_bytes())
        raw = body.getvalue()
        artifact = {"id": number * 10, "name": w.NAME, "expired": False, "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
                    "size_in_bytes": len(raw), "workflow_run": {"id": number, "head_sha": "a" * 40, "head_branch": "main"}}
        self.github[number] = (run, artifact, raw)
        return generation

    def api(self, path):
        parts = path.split("?")[0].split("/")
        if parts[1] == "workflows":
            return json.dumps({"workflow_runs": [r for _, (r, _, _) in sorted(self.github.items(), reverse=True)]}).encode()
        if parts[1] == "artifacts":
            return self.github[int(parts[2]) // 10][2]
        run, artifact, _ = self.github[int(parts[2])]
        return json.dumps({"artifacts": [artifact]} if parts[-1] == "artifacts" else run).encode()

    def work(self, *, page=4, hours=8, copies=1, status=504, answer=None, lost=False, **first):
        """(receipt, pages asked) of a run after an outage at `page` that `copies` runs handed on."""
        w, self.github, asked = self.worker, {}, []
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            at = NOW - timedelta(hours=hours)
            self.checkpoint(root / "before", page, [{"stream": "tariffs", "page": page - 1, "status": 200}], at - timedelta(hours=2))
            old = json.loads((root / "before/current.json").read_bytes())["generation"]
            self.checkpoint(root / "failed", page, [self.outage(page, status)], at)
            generation = self.execution(100, root / "failed", at - timedelta(seconds=30), state="supplier_error", parentRunId=99, parentGeneration=old, **first)
            for n in range(copies):
                self.execution(101 + n, root / "failed", at + timedelta(hours=1, minutes=n), state="supplier_error", parentRunId=100 + n, parentGeneration=generation)
            if lost:
                self.github[100][1]["digest"] = "sha256:" + "0" * 64
            self.execution(200, root / "before", NOW, None, state="partial")
            self.github[200][0].update(status="in_progress")

            def batch(specs, work, **options):
                asked.append(page)
                self.checkpoint(work / "checkpoints/ES_reve_stream", page + (answer is None),
                                [answer or {"stream": "tariffs", "page": page, "status": 200}], NOW)
                return {"status": "incomplete"}
            env = {"GITHUB_RUN_ID": "200", "GITHUB_SHA": "a" * 40, "REVE_CONTINUOUS": "1", "GH_TOKEN": "x"}
            # The names bound as defaults keep the real transport: give them the fake one.
            first_run, restore = w.previous_run, w.restore
            with patch.dict(os.environ, env), patch.object(w, "api", self.api), patch.object(w, "run_batch", batch), patch("builtins.print"), \
                    patch.object(w, "read_sources", lambda: [{"id": w.ID}]), \
                    patch.object(w, "previous_run", lambda current: first_run(current, self.api)), patch.object(w, "restore", lambda run, target: restore(run, target, self.api)):
                try:
                    w.collect(root / "out")
                except RuntimeError as error:
                    self.assertIn("Supplier batch failed", str(error))
            return json.loads((root / "out/retained/receipt.json").read_bytes()), asked

    def test_an_outage_is_asked_again_once_the_hour_is_over(self):
        for copies in (0, 1, 3):
            receipt, asked = self.work(copies=copies)
            self.assertEqual((asked, receipt["state"], receipt["retryOf"], receipt["retries"], receipt["cycleId"], receipt["parentRunId"]),
                             ([4], "partial", 100, 1, 5, 100 + copies))

    def test_nothing_is_asked_too_early_after_a_refusal_or_without_proof(self):
        for case in ({"hours": .5}, {"status": 403}, {"status": 401}, {"lost": True}, {"hours": 2, "retryOf": 90, "retries": 1}, {"hours": 200, "retryOf": 90, "retries": 3}):
            receipt, asked = self.work(**case)
            self.assertEqual((asked, receipt["state"], "retryOf" in receipt), ([], "supplier_error", False), case)

    def test_later_tries_are_further_apart(self):
        receipt, asked = self.work(hours=3.2, retryOf=90, retries=1, answer=self.outage(4))
        self.assertEqual((asked, receipt["state"], receipt["retryOf"], receipt["retries"]), ([4], "supplier_error", 100, 2))
        self.assertEqual(self.work(hours=11, retryOf=90, retries=2)[1], [])
        self.assertEqual(self.work(hours=12.2, retryOf=90, retries=2)[1], [4])


if __name__ == "__main__":
    unittest.main()
