"""Test execution-only criteria against trusted checks, not model claims."""
import unittest

from penny.qc.execution_criteria import execution_criteria_reference
from penny.qc.execution_evidence import check_reference
from penny.qc.result import result_sha256
from penny.qc.review_gate import verify_review_gate
import test_qc_semantic_evidence as fixtures
from test_qc_result import LIMITS


class ExecutionCriterionTests(unittest.TestCase):
    def setUp(self):
        # Reuse the existing immutable review fixture, not its test methods.
        fixture = fixtures.SemanticEvidenceTests()
        fixture.setUp()
        self.fixture = fixture
        self.result = fixture.result
        self.record = fixture.execution
        self.record["check_id"] = "unit-tests"
        self.result["deterministic_checks"][0].update(
            check_id="unit-tests", evidence_ref=check_reference(self.record))
        self.result["criteria_results"][0]["evidence_ref"] = execution_criteria_reference([self.record])
        self.result["result_sha256"] = result_sha256(self.result)

    def verify(self, *, observations=None, semantic_map=None, execution_map=None, required=None):
        f = self.fixture
        return verify_review_gate(
            self.result, f.request, artifacts={f.path: f.raw},
            observations=[] if observations is None else observations,
            required_artifacts_by_criterion={} if semantic_map is None else semantic_map,
            required_checks_by_criterion={"tests": ["unit-tests"]} if execution_map is None else execution_map,
            approved_criteria={"tests": "All tests pass"}, expected_contract_id="python-module",
            expected_contract_version="1", execution_records=[self.record],
            required_check_ids={"unit-tests"} if required is None else required,
            expected_model=f.model, expected_model_digest=f.model_digest,
            expected_context=8192, expected_think=True, max_output_tokens=2048,
            limits=LIMITS,
            now=1000, authenticated_principal="nucbox-qc-key")

    def test_execution_only_pass_needs_no_ai_observation(self):
        self.assertTrue(self.verify())

    def test_model_observation_cannot_substitute_for_execution(self):
        with self.assertRaisesRegex(ValueError, "do not cover"):
            self.verify(observations=[self.fixture.observation])

    def test_ambiguous_criterion_type_rejected(self):
        with self.assertRaisesRegex(ValueError, "disjoint partition"):
            self.verify(semantic_map={"tests": [self.fixture.path]})

    def test_missing_criterion_type_rejected(self):
        with self.assertRaisesRegex(ValueError, "disjoint partition"):
            self.verify(execution_map={})

    def test_wrong_check_reference_rejected(self):
        self.result["criteria_results"][0]["evidence_ref"] = "sha256:" + "0" * 64
        self.result["result_sha256"] = result_sha256(self.result)
        with self.assertRaisesRegex(ValueError, "contradicts independent"):
            self.verify()

    def test_unrun_check_cannot_be_called_satisfied(self):
        self.record.update(status="not_run", log_sha256=None)
        self.result["verdict"] = "blocked"
        self.result["limitations"] = ["Independent check did not run"]
        self.result["deterministic_checks"][0].update(
            status="not_run", evidence_ref=check_reference(self.record))
        self.result["criteria_results"][0]["evidence_ref"] = execution_criteria_reference([self.record])
        self.result["result_sha256"] = result_sha256(self.result)
        with self.assertRaisesRegex(ValueError, "contradicts independent"):
            self.verify()

    def test_unrun_check_blocks_criterion(self):
        self.record.update(status="not_run", log_sha256=None)
        self.result["verdict"] = "blocked"
        self.result["limitations"] = ["Independent check did not run"]
        self.result["deterministic_checks"][0].update(
            status="not_run", evidence_ref=check_reference(self.record))
        self.result["criteria_results"][0].update(
            status="blocked", evidence_ref=execution_criteria_reference([self.record]))
        self.result["result_sha256"] = result_sha256(self.result)
        self.assertTrue(self.verify())
