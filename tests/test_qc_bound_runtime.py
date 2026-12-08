"""Native boundary regressions with synthetic claims, actual manifest/storage."""
from hashlib import sha256
import os
from types import SimpleNamespace as Row
import unittest
from unittest.mock import patch

from penny.qc.bound_runtime import _claim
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
        self.case.event.payload["source_status"] = "ready"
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
