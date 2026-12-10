"""Native boundary regressions with synthetic claims, actual manifest/storage."""
from hashlib import sha256
import os
from types import SimpleNamespace as Row
import unittest
from unittest.mock import MagicMock, patch

from penny.qc.bound_runtime import _claim, _review_with_recovery
from penny.qc.p01_review_worker import P01ReviewPolicy
from penny.qc.web_review_worker import WebReviewPolicy
from penny.qc.native_manifest import build_request
from penny.qc.hermes_submission import submit_for_review
from penny.qc.submission_archive import load_submission
import test_qc_hermes_submission as fixtures


class BoundRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.case = c = fixtures.NativeSubmissionTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.context = {"board":"penny-business", "db":"/private/test.db",
            "task_id":"task-1", "run_id":1, "claim_lock":"claim",
            "workspace":c.lane.workspace, "profile":"penny"}
        self.policy = Row(submission=c.lane, db=self.context["db"])
        c.task.id = "task-1"
        self.bound = Row(kind="worker_bound", id=2, run_id=1,
                         payload={"pid":os.getpid(), "claim_lock":"claim"})
        c.kb.list_events.return_value = [c.event, self.bound]
        kernel = patch("penny.qc.hermes_review._kernel", return_value=c.kb)
        kernel.start()
        self.addCleanup(kernel.stop)
        live = patch("penny.qc.bound_runtime._live", return_value=True)
        self.live = live.start()
        self.addCleanup(live.stop)

    def claim(self):
        return _claim(self.case.conn, self.context, self.policy, phase="ready", profile="penny")

    def request(self):
        return build_request("task-1", 1, lane=self.case.lane,
            artifact_kinds={"src/main.py":"source"}, limits=fixtures.LIMITS, now=1000)

    def test_bound_claim_requires_exact_policy_pid_and_lease(self):
        self.claim()
        self.bound.payload["pid"] = os.getpid() + 1
        with self.assertRaisesRegex(ValueError, "binding"):
            self.claim()
        self.bound.payload["pid"] = os.getpid()
        self.live.return_value = False
        with self.assertRaisesRegex(ValueError, "binding"):
            self.claim()

    def test_wrong_phase_and_db_fail_closed(self):
        self.case.event.payload["source_status"] = "review"
        with self.assertRaisesRegex(ValueError, "phase"):
            self.claim()
        self.case.event.payload.pop("source_status")
        self.context["db"] = "/other/db"
        with self.assertRaisesRegex(ValueError, "policy"):
            self.claim()

    def test_manifest_hash_is_actual_content_revision(self):
        request = self.request()
        self.assertEqual(request["submission"]["revision"], request["submission"]["manifest_sha256"])
        self.assertEqual(request["artifacts"][0]["sha256"], sha256(self.case.raw).hexdigest())
        self.assertEqual(request, self.request())
        receipt = submit_for_review(self.case.conn, request, lane=self.case.lane,
            producer_run_id=1, limits=fixtures.LIMITS, now=1000)
        saved, artifacts = load_submission(self.case.lane.archive_root,
            receipt["request_sha256"], limits=fixtures.LIMITS, now=1000)
        self.assertEqual(saved, request)
        self.assertEqual(artifacts["src/main.py"], self.case.raw)

    def test_modified_bytes_after_manifest_refused(self):
        request = self.request()
        self.case.path.write_bytes(b"hello world?")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            submit_for_review(self.case.conn, request, lane=self.case.lane,
                producer_run_id=1, limits=fixtures.LIMITS, now=1000)
        self.case.kb.request_review.assert_not_called()

    def test_symlink_and_oversized_artifact_refused(self):
        self.case.path.unlink()
        self.case.path.symlink_to("/etc/passwd")
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            self.request()
        self.case.path.unlink()
        self.case.path.write_bytes(b"x" * (fixtures.LIMITS.max_file_bytes + 1))
        with self.assertRaisesRegex(ValueError, "byte limit"):
            self.request()


class BoundReviewRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.context = {"task_id": "task-1", "run_id": 7}
        self.policy = Row(db="/private/test.db", submission=object(),
            review=Row(reviewer_profile="qc"), review_policy=P01ReviewPolicy(frozenset(), {}, {}, None, "qc"),
            reference=object(), limits=object(), log_root="/private/logs",
            receipt_root="/private/receipts", good_root="/private/good")
        self.first, self.second = MagicMock(), MagicMock()
        self.connect = MagicMock(side_effect=[self.first, self.second])
        self.claim = self.start_patch("_claim")
        self.execute = self.start_patch("execute_p01_review")
        self.reconcile = self.start_patch("reconcile_review")

    def start_patch(self, name):
        patcher = patch("penny.qc.bound_runtime." + name)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def run_review(self):
        return _review_with_recovery(self.context, self.policy, self.connect)

    def test_terminal_receipt_recovery_uses_fresh_connection(self):
        self.execute.side_effect = OSError("receipt write interrupted")
        receipt = {"status": "reconciled", "native_mutation": False,
                   "action": "request_changes"}
        def recover(conn, task, **kwargs):
            self.first.__exit__.assert_called_once()
            self.assertIs(conn, self.second.__enter__.return_value)
            self.assertEqual(task, "task-1")
            self.assertEqual(kwargs["reviewer_run_id"], 7)
            return receipt
        self.reconcile.side_effect = recover
        self.assertEqual(self.run_review(), receipt)
        self.execute.assert_called_once()
        self.reconcile.assert_called_once()
        self.assertEqual(self.connect.call_count, 2)

    def test_normal_review_does_not_reconcile(self):
        receipt = {"action": "prepare_promotion"}
        self.execute.return_value = receipt
        self.assertEqual(self.run_review(), receipt)
        self.reconcile.assert_not_called()
        self.connect.assert_called_once()

    def test_unauthenticated_claim_cannot_recover(self):
        self.claim.side_effect = ValueError("stale claim")
        with self.assertRaisesRegex(ValueError, "stale claim"):
            self.run_review()
        self.execute.assert_not_called()
        self.reconcile.assert_not_called()

    def test_pending_intent_preserves_original_failure(self):
        self.execute.side_effect = OSError("native transition uncertain")
        self.reconcile.return_value = {"status": "pending", "native_mutation": False}
        with self.assertRaisesRegex(OSError, "transition uncertain"):
            self.run_review()
        self.execute.assert_called_once()
        self.reconcile.assert_called_once()

    def test_conflicting_or_missing_intent_preserves_original_failure(self):
        self.execute.side_effect = OSError("native transition uncertain")
        self.reconcile.side_effect = ValueError("terminal proof mismatch")
        with self.assertRaisesRegex(OSError, "transition uncertain"):
            self.run_review()
        self.execute.assert_called_once()
        self.reconcile.assert_called_once()


    def test_unknown_policy_never_falls_back_to_scripture(self):
        self.policy.review_policy = Row(semantic_map={})
        with self.assertRaisesRegex(ValueError, "Unsupported bound review"):
            self.run_review()
        self.execute.assert_not_called()

    def test_web_route_requires_commissioned_link(self):
        self.policy.review_policy = WebReviewPolicy(frozenset(), {}, {}, None, "qc")
        with self.assertRaisesRegex(ValueError, "not commissioned"):
            self.run_review()
        self.execute.assert_not_called()
