import unittest
from penny.qc.common import ValidationLimits
from penny.qc.request import manifest_sha256
from penny.qc.result import result_sha256, validate_review_result

LIMITS = ValidationLimits(100000, 10, 20000, 50000, 10, 10, 10, 10, 10, 1000, 240)


def request():
    artifacts=[{"relative_path":"src/main.py", "sha256":"a"*64, "size_bytes":12, "kind":"source"}]
    return {"schema_version":1, "review_id":"00000000-0000-4000-8000-000000000001",
        "task":{"board":"production", "task_id":"task-1", "producer_assignee":"penny", "producer_run_id":"run-1"},
        "submission":{"revision":"b"*40, "manifest_sha256":manifest_sha256(artifacts),
            "submitted_at":900, "contract_id":"python-module", "contract_version":"1"},
        "artifacts":artifacts, "acceptance_criteria":[{"id":"tests", "text":"All tests pass"}],
        "deterministic_evidence":[]}


def result(verdict="pass"):
    row={"schema_version":1, "review_id":"00000000-0000-4000-8000-000000000001",
        "task_id":"task-1", "revision":"b"*40, "manifest_sha256":manifest_sha256(request()["artifacts"]),
        "reviewer":{"principal":"nucbox-qc-key", "worker_id":"nucbox-qc", "model":"qwen3:14b", "model_digest":"c"*64},
        "verdict":verdict, "reviewed_at":950,
        "deterministic_checks":[{"check_id":"manifest-integrity", "status":"passed", "evidence_ref":"sha256:proof"}],
        "criteria_results":[{"criterion_id":"tests", "status":"satisfied", "evidence_ref":"test-run:proof"}],
        "findings":[], "limitations":[], "result_sha256":""}
    row["result_sha256"]=result_sha256(row)
    return row


class ResultTests(unittest.TestCase):
    def test_valid_independent_pass(self):
        row=result()
        self.assertIs(validate_review_result(row, request(), limits=LIMITS, now=1000,
            authenticated_principal="nucbox-qc-key"), row)

    def test_self_review_rejected(self):
        row=result(); row["reviewer"]["principal"]="penny"
        row["result_sha256"]=result_sha256(row)
        with self.assertRaisesRegex(ValueError, "not independent"):
            validate_review_result(row, request(), limits=LIMITS, now=1000,
                authenticated_principal="penny")

    def test_wrong_revision_rejected(self):
        row=result(); row["revision"]="d"*40
        row["result_sha256"]=result_sha256(row)
        with self.assertRaisesRegex(ValueError, "revision"):
            validate_review_result(row, request(), limits=LIMITS, now=1000,
                authenticated_principal="nucbox-qc-key")

    def test_pass_with_failed_check_rejected(self):
        row=result(); row["deterministic_checks"][0]["status"]="failed"
        row["result_sha256"]=result_sha256(row)
        with self.assertRaisesRegex(ValueError, "Pass verdict"):
            validate_review_result(row, request(), limits=LIMITS, now=1000,
                authenticated_principal="nucbox-qc-key")

    def test_result_digest_tampering_rejected(self):
        row=result(); row["findings"].append({"tampered":True})
        with self.assertRaises(ValueError):
            validate_review_result(row, request(), limits=LIMITS, now=1000,
                authenticated_principal="nucbox-qc-key")

    def test_pass_cannot_omit_submitted_check(self):
        req = request()
        req["deterministic_evidence"] = [
            {"check_id": "unit-tests", "status": "passed",
             "evidence_sha256": "e"*64, "summary": "Producer test report"}]
        row = result()
        with self.assertRaisesRegex(ValueError, "omits submitted"):
            validate_review_result(row, req, limits=LIMITS, now=1000,
                authenticated_principal="nucbox-qc-key")

    def test_pass_with_independently_repeated_check(self):
        req = request()
        req["deterministic_evidence"] = [
            {"check_id": "unit-tests", "status": "not_run",
             "evidence_sha256": None, "summary": "Not run by producer"}]
        row = result()
        row["deterministic_checks"].append(
            {"check_id": "unit-tests", "status": "passed", "evidence_ref": "review:test-log"})
        row["result_sha256"] = result_sha256(row)
        self.assertIs(validate_review_result(row, req, limits=LIMITS, now=1000,
            authenticated_principal="nucbox-qc-key"), row)

    def test_blocked_cannot_hide_failed_check(self):
        row = result("blocked")
        row["limitations"] = ["Additional evidence unavailable"]
        row["deterministic_checks"][0]["status"] = "failed"
        row["result_sha256"] = result_sha256(row)
        with self.assertRaisesRegex(ValueError, "Blocked verdict"):
            validate_review_result(row, request(), limits=LIMITS, now=1000,
                authenticated_principal="nucbox-qc-key")

    def test_duplicate_finding_id_rejected(self):
        row = result()
        finding = {"id": "f1", "severity": "info", "artifact": "src/main.py",
                   "location": "1", "criterion_id": "tests", "summary": "Observation",
                   "evidence_ref": "review:observation"}
        row["findings"] = [finding, dict(finding)]
        row["result_sha256"] = result_sha256(row)
        with self.assertRaisesRegex(ValueError, "Duplicate finding ID"):
            validate_review_result(row, request(), limits=LIMITS, now=1000,
                authenticated_principal="nucbox-qc-key")


if __name__ == "__main__":
    unittest.main()
