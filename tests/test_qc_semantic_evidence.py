"""End-to-end pure evidence gate tests; no filesystem, network or model calls."""
from hashlib import sha256
import unittest

from penny.qc.execution_evidence import check_reference
from penny.qc.common import canonical_sha256
from penny.qc.request import manifest_sha256
from penny.qc.result import result_sha256
from penny.qc.semantic_evidence import criteria_reference, verify_semantic_evidence
from penny.qc.review_gate import verify_review_gate
from test_qc_result import LIMITS, request, result


class SemanticEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.request = request()
        self.raw = b"return a + b"
        artifact = self.request["artifacts"][0]
        self.path = artifact["relative_path"]
        artifact.update(size_bytes=len(self.raw), sha256=sha256(self.raw).hexdigest())
        self.request["submission"]["manifest_sha256"] = manifest_sha256(self.request["artifacts"])
        self.model = "qwen3:14b"
        self.model_digest = "c" * 64
        self.observation = {
            "review_id": self.request["review_id"], "task_id": "task-1",
            "revision": self.request["submission"]["revision"],
            "manifest_sha256": self.request["submission"]["manifest_sha256"],
            "request_sha256": canonical_sha256(self.request),
            "contract_id": "python-module", "contract_version": "1",
            "criterion_id": "tests", "artifact_path": self.path,
            "artifact_sha256": artifact["sha256"],
            "observation": {"status": "satisfied", "line": 1,
                            "quote": "return a + b", "reason": "Matches requirement"},
            "model": self.model, "model_digest": self.model_digest,
            "context": 8192, "think": True, "max_output_tokens": 2048,
            "prompt_eval_count": 20, "eval_count": 10,
        }
        self.required = {"tests": [self.path]}
        self.approved_criteria = {"tests": "All tests pass"}
        self.result = result()
        self.result["manifest_sha256"] = self.request["submission"]["manifest_sha256"]
        self.result["reviewer"]["model"] = self.model
        self.result["reviewer"]["model_digest"] = self.model_digest
        self.result["criteria_results"][0]["evidence_ref"] = criteria_reference([self.observation])
        self.execution = {"review_id": self.result["review_id"], "task_id": "task-1",
            "revision": self.result["revision"], "manifest_sha256": self.result["manifest_sha256"],
            "check_id": "manifest-integrity", "status": "passed",
            "log_sha256": "f" * 64, "finished_at": 925}
        self.result["deterministic_checks"][0]["evidence_ref"] = check_reference(self.execution)
        self.result["result_sha256"] = result_sha256(self.result)

    def verify_semantic(self, observations=None, required=None, expected_think=True, expected_temperature=0.0):
        return verify_semantic_evidence(
            self.result, self.request, artifacts={self.path: self.raw},
            observations=[self.observation] if observations is None else observations,
            required_artifacts_by_criterion=self.required if required is None else required,
            approved_criteria=self.approved_criteria,
            expected_contract_id="python-module", expected_contract_version="1",
            expected_model=self.model, expected_model_digest=self.model_digest,
            expected_context=8192, expected_think=expected_think, max_output_tokens=2048,
            limits=LIMITS, now=1000, authenticated_principal="nucbox-qc-key",
            expected_temperature=expected_temperature)

    def test_semantic_evidence_matches_result(self):
        self.assertTrue(self.verify_semantic())

    def test_named_reasoning_evidence_bound_exactly(self):
        self.observation["think"] = "medium"
        self.result["criteria_results"][0]["evidence_ref"] = criteria_reference([self.observation])
        self.result["result_sha256"] = result_sha256(self.result)
        self.assertTrue(self.verify_semantic(expected_think="medium"))
        with self.assertRaisesRegex(ValueError, "configuration mismatch"):
            self.verify_semantic(expected_think="high")
        with self.assertRaisesRegex(ValueError, "configuration mismatch"):
            self.verify_semantic(expected_think=True)

    def test_sampling_evidence_matches_approved_setting(self):
        self.observation["temperature"] = 0.2
        self.result["criteria_results"][0]["evidence_ref"] = criteria_reference([self.observation])
        self.result["result_sha256"] = result_sha256(self.result)
        self.assertTrue(self.verify_semantic(expected_temperature=0.2))
        with self.assertRaisesRegex(ValueError, "configuration mismatch"):
            self.verify_semantic(expected_temperature=0.7)
        with self.assertRaises(ValueError):
            self.verify_semantic()
        del self.observation["temperature"]
        with self.assertRaises(ValueError):
            self.verify_semantic(expected_temperature=0.2)

    def test_tampered_artifact_rejected(self):
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            verify_semantic_evidence(
                self.result, self.request, artifacts={self.path: b"return a - b"},
                observations=[self.observation], required_artifacts_by_criterion=self.required,
                approved_criteria=self.approved_criteria,
                expected_contract_id="python-module", expected_contract_version="1",
                expected_model=self.model, expected_model_digest=self.model_digest,
                expected_context=8192, expected_think=True, max_output_tokens=2048,
                limits=LIMITS, now=1000, authenticated_principal="nucbox-qc-key")

    def test_wrong_model_digest_rejected(self):
        self.observation["model_digest"] = "d" * 64
        with self.assertRaisesRegex(ValueError, "configuration mismatch"):
            self.verify_semantic()

    def test_missing_observation_rejected(self):
        with self.assertRaisesRegex(ValueError, "do not cover"):
            self.verify_semantic(observations=[])

    def test_duplicate_observation_rejected(self):
        with self.assertRaisesRegex(ValueError, "do not cover"):
            self.verify_semantic(observations=[self.observation, self.observation])

    def test_wrong_quote_rejected(self):
        self.observation["observation"]["quote"] = "return a + b / 1"
        with self.assertRaisesRegex(ValueError, "exact artifact line"):
            self.verify_semantic()

    def test_wrong_revision_rejected(self):
        self.observation["revision"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "identity"):
            self.verify_semantic()

    def test_criterion_status_mismatch_rejected(self):
        self.result["criteria_results"][0]["status"] = "violated"
        self.result["result_sha256"] = result_sha256(self.result)
        with self.assertRaisesRegex(ValueError, "Pass verdict"):
            self.verify_semantic()

    def test_modified_criterion_text_rejected(self):
        self.request["acceptance_criteria"][0]["text"] = "Weakened requirement"
        with self.assertRaisesRegex(ValueError, "differ from owner-approved"):
            self.verify_semantic()

    def test_owner_map_must_cover_every_criterion(self):
        with self.assertRaisesRegex(ValueError, "cover every criterion"):
            self.verify_semantic(required={})

    def test_token_budget_overrun_rejected(self):
        self.observation["eval_count"] = 4096
        with self.assertRaisesRegex(ValueError, "token budget"):
            self.verify_semantic()

    def test_complete_semantic_and_execution_gate(self):
        self.assertTrue(verify_review_gate(
            self.result, self.request, artifacts={self.path: self.raw},
            observations=[self.observation], required_artifacts_by_criterion=self.required,
            approved_criteria=self.approved_criteria,
            expected_contract_id="python-module", expected_contract_version="1",
            execution_records=[self.execution], required_check_ids={"manifest-integrity"},
            expected_model=self.model, expected_model_digest=self.model_digest,
            expected_context=8192, expected_think=True, max_output_tokens=2048,
            limits=LIMITS, now=1000, authenticated_principal="nucbox-qc-key"))

    def test_final_gate_rejects_missing_execution_record(self):
        with self.assertRaisesRegex(ValueError, "check sets differ"):
            verify_review_gate(
                self.result, self.request, artifacts={self.path: self.raw},
                observations=[self.observation], required_artifacts_by_criterion=self.required,
                approved_criteria=self.approved_criteria,
                expected_contract_id="python-module", expected_contract_version="1",
                execution_records=[], required_check_ids={"manifest-integrity"},
                expected_model=self.model, expected_model_digest=self.model_digest,
                expected_context=8192, expected_think=True, max_output_tokens=2048,
                limits=LIMITS, now=1000, authenticated_principal="nucbox-qc-key")


if __name__ == "__main__":
    unittest.main()
