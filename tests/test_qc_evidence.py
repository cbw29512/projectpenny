"""Evidence boundary regressions; no live inference or filesystem access."""
from copy import deepcopy
from hashlib import sha256
import unittest

from penny.qc.bundle import verify_artifact_bytes
from penny.qc.execution_evidence import check_reference, verify_execution_evidence
from penny.qc.request import manifest_sha256
from penny.qc.result import result_sha256
from test_qc_result import LIMITS, request, result


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.request = request()
        self.raw = b"return a + b"
        row = self.request["artifacts"][0]
        self.path = row["relative_path"]
        row.update(size_bytes=len(self.raw), sha256=sha256(self.raw).hexdigest())
        self.request["submission"]["manifest_sha256"] = manifest_sha256(self.request["artifacts"])

    def verify(self, artifacts):
        return verify_artifact_bytes(self.request, artifacts, limits=LIMITS, now=1000)

    def test_exact_bytes_are_read_only(self):
        verified = self.verify({self.path: self.raw})
        self.assertEqual(verified[self.path], self.raw)
        with self.assertRaises(TypeError):
            verified[self.path] = b"changed"

    def test_same_size_tampering(self):
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.verify({self.path: b"return a - b"})

    def test_size_mismatch(self):
        with self.assertRaisesRegex(ValueError, "size mismatch"):
            self.verify({self.path: b"short"})

    def test_missing_or_extra_artifact(self):
        for mapping in ({}, {self.path: self.raw, "extra.txt": b"x"}):
            with self.subTest(mapping=mapping), self.assertRaises(ValueError):
                self.verify(mapping)

    def test_mutable_bytes_rejected(self):
        with self.assertRaisesRegex(ValueError, "immutable"):
            self.verify({self.path: bytearray(self.raw)})


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.request = request()
        self.result = result()
        self.record = {key: self.result[key] for key in
                       ("review_id", "task_id", "revision", "manifest_sha256")}
        self.record.update(check_id="manifest-integrity", status="passed",
                           log_sha256="f"*64, finished_at=925)
        self.result["deterministic_checks"][0]["evidence_ref"] = check_reference(self.record)
        self.required = {"manifest-integrity"}

    def verify(self, records=None):
        self.result["result_sha256"] = result_sha256(self.result)
        return verify_execution_evidence(
            self.result, self.request, records=[self.record] if records is None else records,
            required_check_ids=self.required, limits=LIMITS, now=1000,
            authenticated_principal="nucbox-qc-key")

    def test_trusted_execution_matches(self):
        self.assertTrue(self.verify())

    def test_invented_reference_rejected(self):
        self.result["deterministic_checks"][0]["evidence_ref"] = "fake:test-pass"
        with self.assertRaisesRegex(ValueError, "contradicts"):
            self.verify()

    def test_failed_execution_cannot_be_called_passed(self):
        self.record["status"] = "failed"
        self.result["deterministic_checks"][0]["evidence_ref"] = check_reference(self.record)
        with self.assertRaisesRegex(ValueError, "contradicts"):
            self.verify()

    def test_missing_required_check(self):
        self.required.add("unit-tests")
        with self.assertRaisesRegex(ValueError, "owner-required"):
            self.verify()

    def test_empty_required_contract_rejected_for_pass(self):
        self.required.clear()
        with self.assertRaisesRegex(ValueError, "owner-required"):
            self.verify()

    def test_old_revision(self):
        self.record["revision"] = "d"*40
        with self.assertRaisesRegex(ValueError, "submission mismatch"):
            self.verify()

    def test_record_outside_review_interval(self):
        self.record["finished_at"] = 899
        with self.assertRaisesRegex(ValueError, "outside review"):
            self.verify()

    def test_duplicate_record(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.verify([self.record, deepcopy(self.record)])

    def test_missing_execution_record(self):
        with self.assertRaisesRegex(ValueError, "check sets differ"):
            self.verify([])

    def test_unreported_failed_record_rejected(self):
        other = dict(self.record, check_id="unit-tests", status="failed")
        with self.assertRaisesRegex(ValueError, "check sets differ"):
            self.verify([self.record, other])


if __name__ == "__main__":
    unittest.main()
