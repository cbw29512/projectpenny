"""Exercise archive-to-native-review round trip with synthetic native state."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Row
import unittest
from unittest.mock import Mock, patch

from penny.qc.common import canonical_bytes, canonical_sha256
from penny.qc.hermes_review import NativeReviewLane
from penny.qc.hermes_review_intake import load_native_review, apply_archived_review
from penny.qc.hermes_submission import NativeSubmissionLane
from penny.qc.request import manifest_sha256
from penny.qc.submission_archive import archive_submission, load_submission
from test_qc_request import LIMITS, request


class ReviewIntakeTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        self.archive = root / "archive"
        self.archive.mkdir(mode=0o700)
        self.workspace = root / "work"
        self.workspace.mkdir()
        self.raw = b"hello world!"
        self.path = "src/main.py"
        self.req = request()
        self.req["task"].update(board="penny-business", producer_run_id="1")
        self.req["artifacts"][0]["sha256"] = sha256(self.raw).hexdigest()
        self.req["submission"]["manifest_sha256"] = manifest_sha256(self.req["artifacts"])
        self.key = archive_submission(self.archive, self.req, {self.path: self.raw},
                                      limits=LIMITS, now=1000)
        self.file = self.archive / (self.key + ".json")
        self.lane = NativeSubmissionLane("penny-business", "penny", "qc",
            str(self.workspace), str(self.archive), frozenset({self.path}),
            "python-module", "1", (("tests", "All tests pass"),))
        self.review = NativeReviewLane("penny-business", "qc", "qc", 2)
        self.kb = Mock()
        self.conn = object()
        self.task = Row(status="running", current_run_id=2, assignee="qc",
            claim_lock="review-claim", workspace_kind="dir", workspace_path=str(self.workspace))
        self.kb.get_task.return_value = self.task
        self.producer = Row(id=1, profile="penny", outcome="review_requested",
            metadata={"penny_review_request_sha256": self.key,
                      "penny_manifest_sha256": self.req["submission"]["manifest_sha256"]})
        self.reviewer = Row(id=2, profile="qc", ended_at=None, outcome=None, started_at=910)
        self.kb.list_runs.return_value = [self.producer, self.reviewer]
        self.handoff = Row(id=10, kind="review_requested", run_id=1,
                           payload={"implementer":"penny", "reviewer":"qc"})
        self.claim = Row(id=11, kind="claimed", run_id=2, payload={"source_status":"review"})
        self.kb.list_events.return_value = [self.handoff, self.claim]
        kernel = patch("penny.qc.hermes_review._kernel", return_value=self.kb)
        kernel.start()
        self.addCleanup(kernel.stop)

    def load(self):
        return load_native_review(self.conn, "task-1", submission_lane=self.lane,
            review_lane=self.review, reviewer_run_id=2, limits=LIMITS, now=1000)

    def test_archive_not_mutable_workspace(self):
        target = self.workspace / self.path
        target.parent.mkdir()
        target.write_bytes(b"tampered")
        req, artifacts = self.load()
        self.assertEqual(req, self.req)
        self.assertEqual(artifacts[self.path], self.raw)
        with self.assertRaises(TypeError):
            artifacts[self.path] = b"other"

    def test_legacy_unbound_submission_and_wrong_reviewer_refused(self):
        self.producer.metadata.pop("penny_review_request_sha256")
        with self.assertRaisesRegex(ValueError, "digest"):
            self.load()
        self.producer.metadata["penny_review_request_sha256"] = self.key
        self.handoff.payload["reviewer"] = None
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.load()

    def test_wrong_contract_and_stale_claim_refused(self):
        old = self.lane
        self.lane = replace(old, contract_version="2")
        with self.assertRaisesRegex(ValueError, "contract"):
            self.load()
        self.lane = old
        self.task.current_run_id = 3
        with self.assertRaisesRegex(ValueError, "claim"):
            self.load()

    def test_tampered_artifact_refused(self):
        row = json.loads(self.file.read_bytes())
        row["artifacts_base64"][self.path] = "aGVsbG8gd29ybGQ/"
        self.file.write_bytes(canonical_bytes(row))
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.load()

    def test_archive_symlink_and_public_permissions_refused(self):
        original = self.file.read_bytes()
        self.file.chmod(0o644)
        with self.assertRaises(ValueError):
            self.load()
        self.file.unlink()
        other = self.archive / "other"
        other.write_bytes(original)
        self.file.symlink_to(other)
        with self.assertRaises(OSError):
            self.load()

    def test_wrong_archive_key_refused(self):
        fake = "a"*64
        (self.archive / (fake + ".json")).write_bytes(self.file.read_bytes())
        (self.archive / (fake + ".json")).chmod(0o600)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            load_submission(self.archive, fake, limits=LIMITS, now=1000)

    def test_apply_uses_archive_and_existing_gate(self):
        evidence = {"limits": LIMITS, "now":1000}
        with patch("penny.qc.hermes_review.apply_review", return_value={"action":"block"}) as apply:
            result = apply_archived_review(self.conn, "task-1", {"synthetic":True},
                submission_lane=self.lane, review_lane=self.review, reviewer_run_id=2,
                evidence=evidence)
            self.assertEqual(result["action"], "block")
            self.assertEqual(apply.call_args.args[1], self.req)
            self.assertEqual(apply.call_args.kwargs["evidence"]["artifacts"], {self.path:self.raw})
            with self.assertRaisesRegex(ValueError, "resolved by intake"):
                apply_archived_review(self.conn, "task-1", {}, submission_lane=self.lane,
                    review_lane=self.review, reviewer_run_id=2,
                    evidence={**evidence, "artifacts":{}})
            apply.assert_called_once()
