"""Native-bound actual deterministic checker, synthetic private reference."""
from dataclasses import replace
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from penny.qc.p01_native_check import CHECK_ID, CANDIDATE, P01Reference, run_native_p01_check
from penny.qc.request import manifest_sha256
from penny.qc.submission_archive import archive_submission
import test_qc_review_intake as intake_fixtures
import test_qc_p01_scripture_check as scripture_fixtures


class NativeP01Tests(unittest.TestCase):
    def setup_case(self, defect=False, candidate_bytes=None):
        case = intake_fixtures.ReviewIntakeTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.case = case
        self.root = case.archive.parent / "logs"
        self.root.mkdir(mode=0o700)
        fixture = scripture_fixtures.P01Tests()
        fixture.setUp()
        source = b"independently pinned synthetic source"
        source_hash = sha256(source).hexdigest()
        fixture.chapter["source"]["sha256"] = source_hash
        if defect:
            fixture.chapter["verses"][2]["text"] = "Incorrect verse."
        candidate = (scripture_fixtures.raw(fixture.chapter)
                     if candidate_bytes is None else candidate_bytes)
        self.reference = P01Reference(source, source_hash, fixture.ref, fixture.ref_digest)
        request = case.req
        request["artifacts"] = [{"relative_path": CANDIDATE, "size_bytes": len(candidate),
                                 "sha256": sha256(candidate).hexdigest(), "kind": "build-output"}]
        request["submission"]["manifest_sha256"] = manifest_sha256(request["artifacts"])
        case.lane = replace(case.lane, approved_paths=frozenset({CANDIDATE}))
        case.key = archive_submission(case.archive, request, {CANDIDATE: candidate},
                                     limits=intake_fixtures.LIMITS, now=1000)
        case.producer.metadata = {"penny_review_request_sha256": case.key,
            "penny_manifest_sha256": request["submission"]["manifest_sha256"]}

    def run_check(self, approved=frozenset({CHECK_ID})):
        c = self.case
        with patch("penny.qc.p01_native_check.time", return_value=1000):
            return run_native_p01_check(c.conn, "task-1", submission_lane=c.lane,
                review_lane=c.review, reviewer_run_id=2, reference=self.reference,
                approved_check_ids=approved, limits=intake_fixtures.LIMITS, log_root=self.root)

    def test_native_archive_check_records_real_log_digest(self):
        self.setup_case()
        record, report = self.run_check()
        self.assertEqual(record["status"], "passed")
        self.assertFalse(report["production_authorized"])
        raw = (self.root / (record["log_sha256"] + ".json")).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), record["log_sha256"])
        log = json.loads(raw)
        self.assertEqual(log["reviewer_run_id"], 2)
        self.assertEqual(log["request_sha256"], self.case.key)
        self.case.kb.complete_task.assert_not_called()

    def test_changed_verse_is_actual_failed_check(self):
        self.setup_case(defect=True)
        record, report = self.run_check()
        self.assertEqual(record["status"], "failed")
        self.assertIn("verse_text:3", report["findings"])
        self.case.kb.request_changes.assert_not_called()

    def test_malformed_archive_is_failed_check_with_durable_log(self):
        self.setup_case(candidate_bytes=b'{"broken":')
        record, report = self.run_check()
        self.assertEqual(record["status"], "failed")
        self.assertEqual(report["findings"], ["invalid_candidate_json"])
        self.assertTrue((self.root / (record["log_sha256"] + ".json")).is_file())
        self.case.kb.complete_task.assert_not_called()

    def test_unapproved_reference_or_check_refused(self):
        self.setup_case()
        with self.assertRaisesRegex(ValueError, "approved"):
            self.run_check(frozenset())
        self.reference = replace(self.reference, comparison=self.reference.comparison + b" ")
        with self.assertRaisesRegex(ValueError, "bytes differ"):
            self.run_check()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_stale_review_cannot_create_execution_evidence(self):
        self.setup_case()
        self.case.task.current_run_id = 99
        with self.assertRaisesRegex(ValueError, "claim"):
            self.run_check()
        self.assertEqual(list(self.root.iterdir()), [])
