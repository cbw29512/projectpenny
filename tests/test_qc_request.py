import unittest
from penny.qc.common import ValidationLimits
from penny.qc.request import manifest_sha256, validate_review_request

LIMITS = ValidationLimits(100000, 10, 20000, 50000, 10, 10, 10, 10, 10, 1000, 240)


def request():
    artifacts = [{"relative_path":"src/main.py", "sha256":"a"*64,
                  "size_bytes":12, "kind":"source"}]
    return {"schema_version":1, "review_id":"00000000-0000-4000-8000-000000000001",
        "task":{"board":"production", "task_id":"task-1", "producer_assignee":"penny", "producer_run_id":"run-1"},
        "submission":{"revision":"b"*40, "manifest_sha256":manifest_sha256(artifacts),
            "submitted_at":900, "contract_id":"python-module", "contract_version":"1"},
        "artifacts":artifacts, "acceptance_criteria":[{"id":"tests", "text":"All tests pass"}],
        "deterministic_evidence":[]}


class RequestTests(unittest.TestCase):
    def test_valid_request(self):
        self.assertEqual(validate_review_request(request(), limits=LIMITS, now=1000)["review_id"],
                         request()["review_id"])

    def test_manifest_mismatch(self):
        row=request(); row["submission"]["manifest_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError, "manifest digest"):
            validate_review_request(row, limits=LIMITS, now=1000)

    def test_path_traversal_and_absolute_paths(self):
        for path in ("../secret", "/etc/passwd", "C:/Windows/win.ini", "src\\file.py", "src//file.py"):
            row=request(); row["artifacts"][0]["relative_path"]=path
            row["submission"]["manifest_sha256"]=manifest_sha256(row["artifacts"])
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_review_request(row, limits=LIMITS, now=1000)

    def test_duplicate_artifact_path(self):
        row=request(); row["artifacts"].append(dict(row["artifacts"][0]))
        row["submission"]["manifest_sha256"]=manifest_sha256(row["artifacts"])
        with self.assertRaisesRegex(ValueError, "Duplicate artifact"):
            validate_review_request(row, limits=LIMITS, now=1000)

    def test_boolean_is_not_integer(self):
        row=request(); row["artifacts"][0]["size_bytes"]=True
        row["submission"]["manifest_sha256"]=manifest_sha256(row["artifacts"])
        with self.assertRaises(ValueError):
            validate_review_request(row, limits=LIMITS, now=1000)

    def test_future_submission_rejected(self):
        row=request(); row["submission"]["submitted_at"]=1001
        with self.assertRaisesRegex(ValueError, "future"):
            validate_review_request(row, limits=LIMITS, now=1000)


if __name__ == "__main__":
    unittest.main()
