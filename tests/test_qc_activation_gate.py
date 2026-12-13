"""Activation must bind exact full examination and deployed runtime."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from penny.qc.activation_gate import (
    EVIDENCE_KEYS, MODULES, SCHEMA, runtime_fingerprint, validate_activation,
)
from penny.qc.adapter_config import AdapterConfig
from penny.qc.semantic_exam_suites import SUITES


class ActivationGateTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for name in MODULES:
            (self.root / (name + ".py")).write_text("# fixture " + name)
        self.config = AdapterConfig("synthetic:1", "a"*64, 8192, False,
                                    4096, 128, 65536, 20)
        self.raw = b'{"fixture":true}'
        self.report = self.root / "report.jsonl"
        self.record = {"schema": SCHEMA, "approval_id": "synthetic-owner-approval",
                       "config_sha256": sha256(self.raw).hexdigest(),
                       "runtime_sha256": runtime_fingerprint(self.root),
                       "report_sha256": "b"*64,
                       "evidence": {key: "c"*64 for key in EVIDENCE_KEYS}}

    def validate(self, *, returned="b"*64, error=None):
        with patch("penny.qc.activation_gate.verify_report",
                   return_value={"report_sha256": returned}, side_effect=error) as verifier:
            result = validate_activation(self.record, config_bytes=self.raw,
                        config=self.config, report_path=self.report, runtime_root=self.root)
            verifier.assert_called_once_with(self.report, self.config, suite=SUITES[1])
            return result

    def test_exact_approval_requires_full_report(self):
        self.assertEqual(self.validate(), "synthetic-owner-approval")

    def test_changed_config(self):
        self.raw += b" "
        with self.assertRaises(ValueError):
            self.validate()

    def test_changed_runtime(self):
        (self.root / "semantic_adapter.py").write_text("# changed")
        with self.assertRaises(ValueError):
            self.validate()

    def test_missing_external_evidence_reference(self):
        del self.record["evidence"]["reviewer_containment"]
        with self.assertRaises(ValueError):
            self.validate()

    def test_mismatched_report(self):
        with self.assertRaises(ValueError):
            self.validate(returned="d"*64)

    def test_report_rejection_is_not_bypassed(self):
        with self.assertRaises(ValueError):
            self.validate(error=ValueError("failed full report"))

    def test_absent_approval(self):
        del self.record["approval_id"]
        with self.assertRaises(ValueError):
            self.validate()
