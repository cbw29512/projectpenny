"""Synthetic native boundary, actual evidence gate and filesystem."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from penny.qc.hermes_review_finalize import finalize_archived_review
from penny.qc.hermes_submission import NativeSubmissionLane
from penny.qc.submission_archive import archive_submission
from penny.qc.good_promotion import prepare_good
import test_qc_hermes_review as native_fixtures


class FinalizationTests(unittest.TestCase):
    def setup_case(self, fail=False):
        case = native_fixtures.NativeReviewTests()
        case.setup_case(fail=fail)
        self.addCleanup(case.doCleanups)
        self.case = case
        self.f, self.kb = case.f, case.kb
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        self.work, self.archive, self.receipts, self.good = [
            root / name for name in ("work", "archive", "receipts", "good")]
        for path in (self.work, self.archive, self.receipts, self.good):
            path.mkdir(mode=0o700)
        self.evidence = dict(case.evidence)
        self.artifacts = self.evidence.pop("artifacts")
        self.key = archive_submission(self.archive, self.f.request, self.artifacts,
            limits=self.evidence["limits"], now=self.evidence["now"])
        case.producer.metadata["penny_manifest_sha256"] = self.f.request["submission"]["manifest_sha256"]
        task = self.kb.get_task.return_value
        task.workspace_kind, task.workspace_path = "dir", str(self.work)
        self.lane = NativeSubmissionLane("penny-business", "penny", "qc",
            str(self.work), str(self.archive), frozenset(self.artifacts),
            "python-module", "1", (("tests", "All tests pass"),))

    def finish(self):
        return finalize_archived_review(self.case.conn, "task-1", self.f.result,
            submission_lane=self.lane, review_lane=self.case.lane, reviewer_run_id=2,
            evidence=self.evidence, receipt_root=self.receipts, good_root=self.good)

    def records(self):
        return [json.loads(p.read_bytes()) for p in self.receipts.glob("*.json")]

    def test_verified_pass_prepares_exact_bytes_then_native_completion(self):
        self.setup_case()
        def complete(*args, **kwargs):
            self.assertEqual((self.good / self.key / self.f.path).read_bytes(), self.f.raw)
            self.assertEqual([r["schema"] for r in self.records()], ["penny.review-intent/v1"])
            return True
        self.kb.complete_task.side_effect = complete
        result = self.finish()
        self.assertEqual(result["action"], "prepare_promotion")
        self.assertEqual({r["schema"] for r in self.records()},
                         {"penny.review-intent/v1", "penny.review-applied/v1"})
        self.kb.complete_task.assert_called_once()

    def test_verified_defect_rework_without_promotion(self):
        self.setup_case(fail=True)
        self.assertEqual(self.finish()["action"], "request_changes")
        self.assertEqual(list(self.good.iterdir()), [])
        self.kb.request_changes.assert_called_once()
        self.kb.complete_task.assert_not_called()

    def test_native_refusal_leaves_intent_and_refuses_repeat(self):
        self.setup_case()
        self.kb.complete_task.return_value = False
        with self.assertRaisesRegex(RuntimeError, "reconcile"):
            self.finish()
        self.assertEqual(len(self.records()), 1)
        with self.assertRaisesRegex(RuntimeError, "reconcile"):
            self.finish()
        self.kb.complete_task.assert_called_once()

    def test_bad_evidence_never_creates_intent_or_good(self):
        self.setup_case()
        self.evidence["execution_records"] = []
        with self.assertRaises(ValueError):
            self.finish()
        self.assertEqual(self.records(), [])
        self.assertEqual(list(self.good.iterdir()), [])
        self.kb.complete_task.assert_not_called()

    def test_conflicting_good_bytes_never_overwritten(self):
        self.setup_case()
        target = self.good / self.key
        target.mkdir(mode=0o700)
        path = target / self.f.path
        path.parent.mkdir(mode=0o700)
        path.write_bytes(b"return a - b")
        path.chmod(0o600)
        with self.assertRaises(ValueError):
            self.finish()
        self.assertEqual(path.read_bytes(), b"return a - b")
        self.kb.complete_task.assert_not_called()
        self.assertEqual(len(self.records()), 1)

    def test_exact_preparation_replay_and_extra_file_refused(self):
        self.setup_case()
        kwargs = dict(limits=self.evidence["limits"], now=self.evidence["now"])
        path = prepare_good(self.good, self.f.request, self.artifacts, **kwargs)
        self.assertEqual(prepare_good(self.good, self.f.request, self.artifacts, **kwargs), path)
        extra = Path(path) / "extra"
        extra.write_bytes(b"unexpected")
        extra.chmod(0o600)
        with self.assertRaisesRegex(ValueError, "inventory"):
            prepare_good(self.good, self.f.request, self.artifacts, **kwargs)

    def test_overlapping_roots_refused(self):
        self.setup_case()
        self.good = self.archive
        with self.assertRaisesRegex(ValueError, "disjoint"):
            self.finish()
        self.assertEqual(self.records(), [])
        self.kb.complete_task.assert_not_called()
