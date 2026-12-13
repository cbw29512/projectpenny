"""Synthetic scheduler boundary tests; no live board or private artifacts."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Row
import unittest
from unittest.mock import Mock, patch

from penny.qc.common import canonical_sha256
from penny.qc.hermes_submission import NativeSubmissionLane, submit_for_review
from penny.qc.request import manifest_sha256
from test_qc_request import LIMITS, request


class NativeSubmissionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        workspace, archive = root / "work", root / "archive"
        workspace.mkdir()
        archive.mkdir(mode=0o700)
        self.raw = b"hello world!"
        self.path = workspace / "src/main.py"
        self.path.parent.mkdir()
        self.path.write_bytes(self.raw)
        self.req = request()
        self.req["task"].update(board="penny-business", producer_run_id="1")
        self.req["artifacts"][0]["sha256"] = sha256(self.raw).hexdigest()
        self.req["submission"]["manifest_sha256"] = manifest_sha256(self.req["artifacts"])
        self.lane = NativeSubmissionLane("penny-business", "penny", "qc",
            str(workspace), str(archive), frozenset({"src/main.py"}),
            "python-module", "1", (("tests", "All tests pass"),))
        self.conn = object()
        self.kb = Mock()
        self.task = Row(status="running", current_run_id=1, assignee="penny",
            claim_lock="claim", workspace_kind="dir", workspace_path=str(workspace))
        self.run = Row(id=1, profile="penny", claim_lock="claim", ended_at=None,
                       outcome=None, started_at=890)
        self.event = Row(id=1, kind="claimed", run_id=1, payload={"lock":"claim", "expires":1200, "run_id":1})
        self.kb.get_task.return_value = self.task
        self.kb.list_runs.return_value = [self.run]
        self.kb.list_events.return_value = [self.event]
        self.kb.request_review.return_value = True
        kernel = patch("penny.qc.hermes_submission._kernel", return_value=self.kb)
        kernel.start()
        self.addCleanup(kernel.stop)

    def submit(self):
        return submit_for_review(self.conn, self.req, lane=self.lane,
                                 producer_run_id=1, limits=LIMITS, now=1000)

    def test_exact_bytes_archived_before_native_review(self):
        request_hash = canonical_sha256(self.req)
        def native(*args, **kwargs):
            row = json.loads((Path(self.lane.archive_root) /
                              (request_hash + ".json")).read_bytes())
            self.assertEqual(row["request"], self.req)
            self.assertEqual(row["artifacts_base64"]["src/main.py"], "aGVsbG8gd29ybGQh")
            self.assertEqual(kwargs["expected_run_id"], 1)
            self.assertEqual(kwargs["reviewer"], "qc")
            self.assertEqual(kwargs["metadata"]["penny_review_request_sha256"], request_hash)
            return True
        self.kb.request_review.side_effect = native
        self.assertEqual(self.submit()["request_sha256"], request_hash)
        self.kb.request_review.assert_called_once()

    def test_self_review_and_wrong_contract_refused(self):
        original = self.lane
        for lane in (replace(original, reviewer_profile="penny"),
                     replace(original, contract_version="2")):
            self.lane = lane
            with self.assertRaises(ValueError):
                self.submit()
        self.kb.request_review.assert_not_called()

    def test_wrong_workspace_or_artifact_refused(self):
        self.task.workspace_path = "/unapproved"
        with self.assertRaisesRegex(ValueError, "claim"):
            self.submit()
        self.task.workspace_path = self.lane.workspace
        self.path.write_bytes(b"hello world?")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.submit()
        self.kb.request_review.assert_not_called()

    def test_review_run_cannot_submit_as_producer(self):
        self.event.payload["source_status"] = "review"
        with self.assertRaisesRegex(ValueError, "producer run"):
            self.submit()
        self.kb.request_review.assert_not_called()

    def test_stale_claim_and_completed_replay_refused(self):
        self.run.claim_lock = "other"
        with self.assertRaises(ValueError):
            self.submit()
        self.run.claim_lock = "claim"
        self.task.status = "review"
        with self.assertRaises(ValueError):
            self.submit()
        self.kb.request_review.assert_not_called()

    def test_conflicting_archive_never_overwritten(self):
        path = Path(self.lane.archive_root) / (canonical_sha256(self.req) + ".json")
        path.write_bytes(b"conflict")
        path.chmod(0o600)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.submit()
        self.assertEqual(path.read_bytes(), b"conflict")
        self.kb.request_review.assert_not_called()

    def test_native_refusal_preserves_archive_for_reconciliation(self):
        self.kb.request_review.return_value = False
        with self.assertRaisesRegex(RuntimeError, "reconcile"):
            self.submit()
        self.assertEqual(len(list(Path(self.lane.archive_root).glob("*.json"))), 1)
        self.kb.request_review.assert_called_once()

    def test_identical_archive_reusable_after_explicit_reconciliation(self):
        self.kb.request_review.return_value = False
        with self.assertRaises(RuntimeError):
            self.submit()
        self.kb.request_review.return_value = True
        self.submit()
        self.assertEqual(len(list(Path(self.lane.archive_root).glob("*.json"))), 1)

    def test_changed_claim_after_archive_refused(self):
        self.kb.get_task.side_effect = [self.task, Row(status="blocked",
            current_run_id=None, assignee="penny", claim_lock=None)]
        with self.assertRaises(ValueError):
            self.submit()
        self.kb.request_review.assert_not_called()
