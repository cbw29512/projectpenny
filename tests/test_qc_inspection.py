"""Verify the handoff from immutable artifact validation to model inspection."""
from hashlib import sha256
import json
import unittest

from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_sha256
from penny.qc.inspection import inspect_submission
from penny.qc.request import manifest_sha256
from penny.qc.semantic_adapter import SemanticAdapter
from test_qc_result import LIMITS, request


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.request = request()
        self.request["acceptance_criteria"][0]["text"] = "Returns the sum of its operands"
        self.raw = b"return a + b"
        descriptor = self.request["artifacts"][0]
        self.path = descriptor["relative_path"]
        descriptor.update(size_bytes=len(self.raw), sha256=sha256(self.raw).hexdigest())
        self.request["submission"]["manifest_sha256"] = manifest_sha256(self.request["artifacts"])
        self.calls = []
        self.adapter = SemanticAdapter(
            AdapterConfig("qwen3:14b", "a"*64, 8192, True, 4000, 2048, 65536, 30),
            self.transport)

    def transport(self, path, payload, **kwargs):
        self.calls.append((path, payload))
        if path == "/api/ps":
            return {"models": [{"name": "qwen3:14b", "digest": "a"*64,
                                 "context_length": 8192}]}
        return {"model": "qwen3:14b", "done": True, "done_reason": "stop",
                "prompt_eval_count": 20, "eval_count": 10,
                "message": {"role": "assistant", "content": json.dumps({"status": "satisfied", "line": 1,
                    "quote": "return a + b", "reason": "Adds operands"})}}

    def inspect(self, *, raw=None, criterion=None, path=None, **kwargs):
        return inspect_submission(self.request, {self.path: self.raw if raw is None else raw},
            criterion_id=self.request["acceptance_criteria"][0]["id"] if criterion is None else criterion,
            artifact_path=self.path if path is None else path,
            approved_criteria={"tests": self.request["acceptance_criteria"][0]["text"]},
            expected_contract_id="python-module", expected_contract_version="1",
            adapter=self.adapter, limits=LIMITS, now=1000,
            **({"required_artifacts_by_criterion": {"tests": [self.path]}} | kwargs))

    def test_verified_identity_and_no_final_verdict(self):
        row = self.inspect()
        self.assertEqual(row["request_sha256"], canonical_sha256(self.request))
        self.assertEqual(row["artifact_sha256"], sha256(self.raw).hexdigest())
        self.assertEqual(row["revision"], self.request["submission"]["revision"])
        self.assertEqual(row["contract_id"], self.request["submission"]["contract_id"])
        self.assertEqual(row["contract_version"], self.request["submission"]["contract_version"])
        self.assertEqual(row["observation"]["status"], "satisfied")
        self.assertNotIn("verdict", row)
        self.assertEqual([p for p, _ in self.calls], ["/api/ps", "/api/chat", "/api/ps"])

    def test_tampering_rejected_before_inference(self):
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.inspect(raw=b"return a - b")
        self.assertFalse(self.calls)

    def test_unknown_criterion_rejected_before_inference(self):
        with self.assertRaisesRegex(ValueError, "Criterion"):
            self.inspect(criterion="invented-criterion")
        self.assertFalse(self.calls)

    def test_modified_criterion_rejected_before_inference(self):
        self.request["acceptance_criteria"][0]["text"] = "Weakened requirement"
        with self.assertRaisesRegex(ValueError, "differ from owner-approved"):
            inspect_submission(self.request, {self.path: self.raw}, criterion_id="tests",
                artifact_path=self.path, approved_criteria={"tests": "Returns the sum of its operands"},
                expected_contract_id="python-module", expected_contract_version="1",
                adapter=self.adapter, limits=LIMITS, now=1000,
                required_artifacts_by_criterion={"tests": [self.path]})
        self.assertFalse(self.calls)

    def test_wrong_contract_version_rejected_before_inference(self):
        with self.assertRaisesRegex(ValueError, "contract identity"):
            inspect_submission(
                self.request, {self.path: self.raw}, criterion_id="tests", artifact_path=self.path,
                approved_criteria={"tests": "Returns the sum of its operands"}, expected_contract_id="python-module",
                expected_contract_version="2", adapter=self.adapter, limits=LIMITS, now=1000)
        self.assertFalse(self.calls)

    def test_unsubmitted_artifact_rejected_before_inference(self):
        with self.assertRaisesRegex(ValueError, "not in the verified"):
            self.inspect(path="extra.txt")
        self.assertFalse(self.calls)


    def test_missing_trusted_mapping_rejected_before_inference(self):
        with self.assertRaisesRegex(ValueError, "criterion maps"):
            self.inspect(required_artifacts_by_criterion=None)
        self.assertFalse(self.calls)

    def test_execution_criterion_never_reaches_local_model(self):
        self.request["acceptance_criteria"][0]["text"] = "All tests pass"
        with self.assertRaisesRegex(ValueError, "cannot be inspected"):
            self.inspect(required_artifacts_by_criterion={},
                         required_checks_by_criterion={"tests": ["unit-tests"]})
        self.assertFalse(self.calls)

    def test_unapproved_artifact_mapping_rejected_before_inference(self):
        with self.assertRaisesRegex(ValueError, "artifact mapping"):
            self.inspect(required_artifacts_by_criterion={"tests": ["missing.txt"]})
        self.assertFalse(self.calls)


if __name__ == "__main__":
    unittest.main()
