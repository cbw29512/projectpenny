"""Use the real evidence gate with synthetic records; never mutate Hermes."""
from dataclasses import replace
import unittest

from penny.qc.common import canonical_sha256
from penny.qc.handoff import ReviewSnapshot, plan_handoff
from penny.qc.result import result_sha256
from penny.qc.semantic_evidence import criteria_reference
from penny.qc.execution_evidence import check_reference
import test_qc_semantic_evidence as good
import test_qc_finding_evidence as bad
from test_qc_result import LIMITS


class HandoffTests(unittest.TestCase):
    def setup_case(self, fail=False):
        fixture = bad.FindingEvidenceTests() if fail else good.SemanticEvidenceTests()
        fixture.setUp()
        self.f = fixture
        fixture.result["reviewer"].update(principal="mac-review-test", worker_id="qc")
        fixture.result["result_sha256"] = result_sha256(fixture.result)
        self.snapshot = ReviewSnapshot(canonical_sha256(fixture.request), "state-1", "review", 0, 2)
        self.evidence = dict(artifacts={fixture.path: fixture.raw},
            observations=[fixture.observation], required_artifacts_by_criterion={"tests": [fixture.path]},
            approved_criteria={"tests": "All tests pass"}, expected_contract_id="python-module",
            expected_contract_version="1", execution_records=[fixture.execution],
            required_check_ids={"manifest-integrity"}, expected_model=fixture.model,
            expected_model_digest=fixture.model_digest, expected_context=8192,
            expected_think=True, max_output_tokens=2048, limits=LIMITS, now=1000,
            authenticated_principal="mac-review-test")

    def plan(self, **changes):
        return plan_handoff(replace(self.snapshot, **changes), self.f.result,
                            self.f.request, evidence=self.evidence)

    def test_verified_pass_only_prepares_promotion(self):
        self.setup_case()
        p = self.plan()
        self.assertEqual(p.action, "prepare_promotion")
        self.assertEqual(p.state_token, "state-1")
        self.assertEqual(p.result_sha256, self.f.result["result_sha256"])
        self.assertEqual(p.revision, self.f.request["submission"]["revision"])

    def test_failure_returns_actual_finding(self):
        self.setup_case(fail=True)
        p = self.plan()
        self.assertEqual(p.action, "request_changes")
        self.assertEqual(p.finding_ids, ("finding-1",))

    def test_missing_or_exhausted_budget_blocks_rework(self):
        self.setup_case(fail=True)
        for changes in (dict(correction_limit=None), dict(corrections_used=2)):
            p = self.plan(**changes)
            self.assertEqual(p.action, "block")
            self.assertEqual(p.finding_ids, ("finding-1",))

    def test_blocked_evidence_is_not_a_defect(self):
        self.setup_case()
        f = self.f
        f.observation["observation"] = {"status":"blocked", "line":None,
            "quote":"", "reason":"Evidence unavailable"}
        f.result["criteria_results"][0].update(status="blocked",
            evidence_ref=criteria_reference([f.observation]))
        f.result.update(verdict="blocked", limitations=["Missing comparison source"])
        f.result["result_sha256"] = result_sha256(f.result)
        p = self.plan()
        self.assertEqual(p.action, "block")
        self.assertEqual(p.finding_ids, ())
        self.assertEqual(p.limitations, ("Missing comparison source",))

    def test_stale_submission_rejected(self):
        self.setup_case()
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.plan(request_sha256="f"*64)

    def test_missing_trusted_execution_rejected(self):
        self.setup_case()
        self.evidence["execution_records"] = []
        with self.assertRaises(ValueError):
            self.plan()

    def test_wrong_worker_and_self_review_rejected(self):
        self.setup_case()
        self.f.result["reviewer"]["worker_id"] = "nucbox-qc"
        self.f.result["result_sha256"] = result_sha256(self.f.result)
        with self.assertRaisesRegex(ValueError, "worker identity"):
            self.plan()
        self.f.result["reviewer"].update(worker_id="qc", principal="penny")
        self.f.result["result_sha256"] = result_sha256(self.f.result)
        self.evidence["authenticated_principal"] = "penny"
        with self.assertRaisesRegex(ValueError, "not independent"):
            self.plan()

    def test_reconciled_receipt_is_idempotent(self):
        self.setup_case()
        self.assertEqual(self.plan(state="applied",
            applied_result=self.f.result["result_sha256"]).action, "noop")
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.plan(state="applied", applied_result="0"*64)

    def test_pending_receipt_not_treated_as_applied(self):
        self.setup_case()
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            self.plan(applied_result=self.f.result["result_sha256"])

    def test_invalid_budget_and_wrong_state_rejected(self):
        self.setup_case()
        for changes in (dict(corrections_used=True), dict(correction_limit=-1),
                        dict(corrections_used=3), dict(state="running")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.plan(**changes)

    def test_explicit_trusted_nucbox_selection(self):
        self.setup_case()
        self.f.result["reviewer"].update(worker_id="nucbox-qc", principal="nucbox-test")
        self.f.result["result_sha256"] = result_sha256(self.f.result)
        self.evidence["authenticated_principal"] = "nucbox-test"
        with self.assertRaisesRegex(ValueError, "worker identity"):
            self.plan()
        self.assertEqual(self.plan(expected_worker_id="nucbox-qc").action,
                         "prepare_promotion")
        with self.assertRaisesRegex(ValueError, "reviewer selection"):
            self.plan(expected_worker_id="penny")

    def test_evidence_cannot_override_trusted_reviewer_selection(self):
        self.setup_case()
        self.evidence["expected_worker_id"] = "nucbox-qc"
        with self.assertRaisesRegex(ValueError, "evidence configuration"):
            self.plan()


    def test_owner_one_correction_limit(self):
        self.setup_case(fail=True)
        self.assertEqual(self.plan(correction_limit=1,corrections_used=0).action,"request_changes")
        second=self.plan(correction_limit=1,corrections_used=1)
        self.assertEqual(second.action,"block")
        self.assertEqual(second.reason,"Approved correction budget exhausted")
        self.assertEqual(second.finding_ids,("finding-1",))
        self.setup_case()
        self.assertEqual(self.plan(correction_limit=1,corrections_used=1).action,"prepare_promotion")
