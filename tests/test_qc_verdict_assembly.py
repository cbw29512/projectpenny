"""Actual gate and synthetic evidence; no model calls or live board changes."""
import unittest

from penny.qc.verdict_assembly import assemble_verdict
from penny.qc.native_review_cycle import run_review_cycle
import test_qc_review_finalize as fixtures


class VerdictAssemblyTests(unittest.TestCase):
    def setup_case(self, fail=False):
        self.case = fixtures.FinalizationTests()
        self.case.setup_case(fail=fail)
        self.addCleanup(self.case.doCleanups)
        self.evidence = {**self.case.evidence, "artifacts": self.case.artifacts}

    def assemble(self, summaries=None):
        return assemble_verdict(self.case.f.request, evidence=self.evidence,
            expected_worker_id="qc", failure_summaries={} if summaries is None else summaries)

    def test_pass_is_derived_and_reproducible(self):
        self.setup_case()
        result = self.assemble()
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result, self.assemble())

    def test_semantic_defect_cannot_be_approved(self):
        self.setup_case(fail=True)
        result = self.assemble()
        self.assertEqual(result["verdict"], "fail")
        self.assertEqual(len(result["findings"]), 1)
        self.assertEqual(result["findings"][0]["artifact"], self.case.f.path)

    def test_unavailable_evidence_blocks(self):
        self.setup_case()
        self.evidence["observations"][0]["observation"] = {
            "status":"blocked", "line":None, "quote":"", "reason":"Reference unavailable"}
        result = self.assemble()
        self.assertEqual(result["verdict"], "blocked")
        self.assertIn("Reference unavailable", result["limitations"][0])

    def test_failed_check_requires_actual_diagnostic(self):
        self.setup_case()
        self.evidence["execution_records"][0]["status"] = "failed"
        with self.assertRaisesRegex(ValueError, "diagnostic"):
            self.assemble()
        result = self.assemble({"manifest-integrity":"Actual check detected a mismatch"})
        self.assertEqual(result["verdict"], "fail")
        self.assertEqual(result["findings"][0]["summary"], "Actual check detected a mismatch")

    def test_execution_only_criterion(self):
        self.setup_case()
        self.evidence.update(observations=[], required_artifacts_by_criterion={},
            required_checks_by_criterion={"tests":["manifest-integrity"]})
        self.assertEqual(self.assemble()["verdict"], "pass")

    def test_missing_check_and_tampered_quote_refused(self):
        self.setup_case()
        records = self.evidence["execution_records"]
        self.evidence["execution_records"] = []
        with self.assertRaisesRegex(ValueError, "coverage"):
            self.assemble()
        self.evidence["execution_records"] = records
        self.evidence["observations"][0]["observation"]["quote"] = "invented"
        with self.assertRaises(ValueError):
            self.assemble()

    def test_full_cycle_reuses_finalizer_and_native_completion(self):
        self.setup_case()
        c = self.case
        evidence = {k:v for k,v in c.evidence.items() if k not in ("limits","now")}
        result = run_review_cycle(c.case.conn, "task-1", submission_lane=c.lane,
            review_lane=c.case.lane, reviewer_run_id=2,
            limits=c.evidence["limits"], now=c.evidence["now"], evidence=evidence,
            failure_summaries={}, receipt_root=c.receipts, good_root=c.good)
        self.assertEqual(result["action"], "prepare_promotion")
        self.assertEqual((c.good / c.key / c.f.path).read_bytes(), c.f.raw)
        c.kb.complete_task.assert_called_once()
