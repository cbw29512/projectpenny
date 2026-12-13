"""Exact configuration and report tamper regressions; no real inference."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from penny.qc.semantic_exam import run
from penny.qc.semantic_report import verify_report
from penny.qc.staged_semantic_exam import exclusive_transport
import test_qc_semantic_exam as fixture_module


class StagedSemanticTests(unittest.TestCase):
    def setUp(self):
        # Reuse the existing known-answer transport; never call a local model.
        fixture = fixture_module.SemanticExamTests()
        fixture.setUp()
        self.cfg = fixture.cfg
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.report = Path(self.temp.name) / "report.jsonl"
        with patch("builtins.print"):
            self.assertEqual(run(self.cfg, self.report,
                                 transport=fixture.fake_transport), 0)
        self.rows = [json.loads(line) for line in self.report.read_text().splitlines()]

    def write_rows(self):
        self.report.write_text("".join(json.dumps(row) + "\n" for row in self.rows))

    def test_valid_report_is_not_authority(self):
        result = verify_report(self.report, self.cfg)
        self.assertTrue(result["summary"]["diagnostic_gate_pass"])
        self.assertFalse(result["production_authorized"])

    def test_config_mismatch(self):
        with self.assertRaises(ValueError):
            verify_report(self.report, replace(self.cfg, think=False))

    def test_old_generic_schema_digest_is_not_exact_qualification(self):
        from penny.qc.common import canonical_sha256
        from penny.qc.semantic_adapter import SCHEMA
        self.rows[0]["schema_sha256"] = canonical_sha256(SCHEMA)
        self.write_rows()
        with self.assertRaises(ValueError):
            verify_report(self.report, self.cfg)

    def test_tampered_summary(self):
        self.rows[-1]["correct"] = 999
        self.write_rows()
        with self.assertRaises(ValueError):
            verify_report(self.report, self.cfg)

    def test_tampered_source_quote(self):
        self.rows[1]["quote"] = "invented"
        self.write_rows()
        with self.assertRaises(ValueError):
            verify_report(self.report, self.cfg)

    def test_duplicate_case(self):
        self.rows[2] = self.rows[1]
        self.write_rows()
        with self.assertRaises(ValueError):
            verify_report(self.report, self.cfg)

    def test_truncated_report(self):
        self.rows.pop()
        self.write_rows()
        with self.assertRaises(ValueError):
            verify_report(self.report, self.cfg)

    def test_competing_model_prevents_chat(self):
        calls = []
        def transport(path, payload=None, **kwargs):
            calls.append(path)
            return {"models": [{"name": self.cfg.model}, {"name": "research"}]}
        call = exclusive_transport(self.cfg, transport)
        with self.assertRaises(RuntimeError):
            call("/api/chat", {})
        self.assertEqual(calls, ["/api/ps"])
