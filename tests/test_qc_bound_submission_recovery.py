"""Producer acknowledgement interruption, real private archive, fake native DB."""
import os
from types import SimpleNamespace as Row
import unittest
from unittest.mock import MagicMock, Mock, patch

from penny.qc.bound_submission import submit_with_recovery
import test_qc_hermes_submission as fixtures


class BoundSubmissionRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.case = c = fixtures.NativeSubmissionTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.context = {"task_id": "task-1", "run_id": 1, "claim_lock": "claim"}
        self.policy = Row(db="/private/test.db", submission=c.lane,
            artifact_kinds={"src/main.py": "source"}, limits=fixtures.LIMITS)
        self.claim = Mock()
        self.first, self.second = MagicMock(), MagicMock()
        self.connect = Mock(side_effect=[self.first, self.second])
        c.kb.list_events.return_value.append(Row(id=2, run_id=1, kind="worker_bound",
            payload={"pid": os.getpid(), "claim_lock": "claim"}))
        c.kb.request_review.side_effect = self.land_then_raise

    def land_then_raise(self, *args, **kwargs):
        c = self.case
        c.run.outcome, c.run.ended_at = "review_requested", 1000
        c.run.metadata = kwargs["metadata"]
        c.task.status, c.task.current_run_id = "review", None
        c.kb.list_events.return_value.append(Row(id=3, run_id=1, kind="review_requested",
            payload={"implementer": "penny", "reviewer": "qc"}))
        raise OSError("acknowledgement interrupted")

    def submit(self):
        with patch("penny.qc.bound_submission.time", return_value=1000):
            return submit_with_recovery(self.context, self.policy, self.connect, claim=self.claim)

    def test_proven_handoff_recovers_on_fresh_connection(self):
        result = self.submit()
        self.first.__exit__.assert_called_once()
        self.assertEqual(self.connect.call_count, 2)
        self.assertEqual(result["request_sha256"],
                         self.case.run.metadata["penny_review_request_sha256"])
        self.case.kb.request_review.assert_called_once()
        self.case.kb.complete_task.assert_not_called()

    def test_no_native_proof_preserves_error(self):
        self.case.kb.request_review.side_effect = OSError("native unavailable")
        with self.assertRaisesRegex(OSError, "native unavailable"):
            self.submit()
        self.case.kb.request_review.assert_called_once()

    def test_conflicting_native_metadata_preserves_error(self):
        def wrong(*args, **kwargs):
            try:
                self.land_then_raise(*args, **kwargs)
            finally:
                self.case.run.metadata["penny_review_request_sha256"] = "0" * 64
        self.case.kb.request_review.side_effect = wrong
        with self.assertRaisesRegex(OSError, "acknowledgement interrupted"):
            self.submit()
        self.case.kb.request_review.assert_called_once()

    def test_wrong_historical_binding_preserves_error(self):
        self.case.kb.list_events.return_value[-1].payload["claim_lock"] = "different"
        with self.assertRaisesRegex(OSError, "acknowledgement interrupted"):
            self.submit()
        self.case.kb.request_review.assert_called_once()

    def test_stale_claim_cannot_recover_or_submit(self):
        self.claim.side_effect = ValueError("stale claim")
        with self.assertRaisesRegex(ValueError, "stale claim"):
            self.submit()
        self.case.kb.request_review.assert_not_called()
        self.connect.assert_called_once()

    def test_normal_native_handoff_does_not_recover(self):
        self.case.kb.request_review.side_effect = None
        self.case.kb.request_review.return_value = True
        self.assertEqual(self.submit()["reviewer"], "qc")
        self.connect.assert_called_once()
        self.case.kb.request_review.assert_called_once()
