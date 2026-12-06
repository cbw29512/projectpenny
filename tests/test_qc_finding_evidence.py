"""Finding-level evidence binding for semantic and deterministic defects."""
from hashlib import sha256
import unittest

from penny.qc.common import canonical_sha256
from penny.qc.execution_evidence import check_reference
from penny.qc.request import manifest_sha256
from penny.qc.result import result_sha256
from penny.qc.review_gate import verify_review_gate
from penny.qc.semantic_evidence import criteria_reference, observation_reference
from test_qc_result import LIMITS, request, result


class FindingEvidenceTests(unittest.TestCase):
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
            "observation": {"status": "violated", "line": 1,
                            "quote": "return a + b", "reason": "Does not satisfy altered criterion"},
            "model": self.model, "model_digest": self.model_digest,
            "context": 8192, "think": True, "max_output_tokens": 2048,
            "prompt_eval_count": 20, "eval_count": 10,
        }
        self.execution = {"review_id": self.request["review_id"], "task_id": "task-1",
            "revision": self.request["submission"]["revision"],
            "manifest_sha256": self.request["submission"]["manifest_sha256"],
            "check_id": "manifest-integrity", "status": "passed",
            "log_sha256": "f" * 64, "finished_at": 925}
        self.result = result("fail")
        self.result["manifest_sha256"] = self.request["submission"]["manifest_sha256"]
        self.result["reviewer"]["model"] = self.model
        self.result["reviewer"]["model_digest"] = self.model_digest
        self.result["criteria_results"][0]["status"] = "violated"
        self.result["criteria_results"][0]["evidence_ref"] = criteria_reference([self.observation])
        self.result["deterministic_checks"][0]["evidence_ref"] = check_reference(self.execution)
        self.result["findings"] = [{
            "id": "finding-1", "severity": "medium", "artifact": self.path,
            "location": "1", "criterion_id": "tests",
            "summary": "The implementation violates the stated criterion",
            "evidence_ref": observation_reference(self.observation),
        }]
        self.result["result_sha256"] = result_sha256(self.result)

    def verify(self):
        return verify_review_gate(
            self.result, self.request, artifacts={self.path: self.raw},
            observations=[self.observation], required_artifacts_by_criterion={"tests": [self.path]},
            approved_criteria={"tests": "All tests pass"},
            expected_contract_id="python-module", expected_contract_version="1",
            execution_records=[self.execution], required_check_ids={"manifest-integrity"},
            expected_model=self.model, expected_model_digest=self.model_digest,
            expected_context=8192, expected_think=True, max_output_tokens=2048,
            limits=LIMITS, now=1000, authenticated_principal="nucbox-qc-key")

    def test_finding_bound_to_exact_violation_passes(self):
        self.assertTrue(self.verify())

    def test_fabricated_finding_reference_rejected(self):
        self.result["findings"][0]["evidence_ref"] = "sha256:" + "0" * 64
        self.result["result_sha256"] = result_sha256(self.result)
        with self.assertRaisesRegex(ValueError, "untrusted or missing"):
            self.verify()

    def test_wrong_finding_location_rejected(self):
        self.result["findings"][0]["location"] = "2"
        self.result["result_sha256"] = result_sha256(self.result)
        with self.assertRaisesRegex(ValueError, "location differs"):
            self.verify()

    def test_violation_cannot_be_info_only(self):
        self.result["findings"][0]["severity"] = "info"
        self.result["findings"].append(dict(self.result["findings"][0], id="finding-2", severity="medium"))
        self.result["result_sha256"] = result_sha256(self.result)
        with self.assertRaisesRegex(ValueError, "severity contradicts"):
            self.verify()

    def test_execution_failure_can_support_finding(self):
        self.observation["observation"].update(status="satisfied", reason="Criterion is met")
        self.result["criteria_results"][0]["status"] = "satisfied"
        self.result["criteria_results"][0]["evidence_ref"] = criteria_reference([self.observation])
        self.execution["status"] = "failed"
        self.result["deterministic_checks"][0]["status"] = "failed"
        self.result["deterministic_checks"][0]["evidence_ref"] = check_reference(self.execution)
        self.result["findings"][0].update(
            severity="high", artifact=None, location=None, criterion_id=None,
            summary="Independent unit tests failed",
            evidence_ref=check_reference(self.execution))
        self.result["result_sha256"] = result_sha256(self.result)
        self.assertTrue(self.verify())

    def test_execution_failure_cannot_claim_source_location(self):
        self.observation["observation"].update(status="satisfied", reason="Criterion is met")
        self.result["criteria_results"][0]["status"] = "satisfied"
        self.result["criteria_results"][0]["evidence_ref"] = criteria_reference([self.observation])
        self.execution["status"] = "failed"
        self.result["deterministic_checks"][0]["status"] = "failed"
        self.result["deterministic_checks"][0]["evidence_ref"] = check_reference(self.execution)
        self.result["findings"][0].update(
            severity="high", artifact=self.path, location="1", criterion_id=None,
            evidence_ref=check_reference(self.execution))
        self.result["result_sha256"] = result_sha256(self.result)
        with self.assertRaisesRegex(ValueError, "cannot claim source location"):
            self.verify()


if __name__ == "__main__":
    unittest.main()

    def test_failed_check_cannot_be_hidden_behind_semantic_finding(self):
        self.execution["status"] = "failed"
        self.result["deterministic_checks"][0].update(
            status="failed", evidence_ref=check_reference(self.execution))
        self.result["result_sha256"] = result_sha256(self.result)
        with self.assertRaisesRegex(ValueError, "omit known defects"):
            self.verify()

        self.result["findings"].append({
            "id": "finding-2", "severity": "high", "artifact": None,
            "location": None, "criterion_id": None,
            "summary": "Independent check failed",
            "evidence_ref": check_reference(self.execution),
        })
        self.result["result_sha256"] = result_sha256(self.result)
        self.assertTrue(self.verify())
