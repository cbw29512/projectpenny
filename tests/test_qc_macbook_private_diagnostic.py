"""Synthetic-only orchestration tests: no inference or production mutation."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import diagnose_macbook_qc_private as local
from penny.qc.adapter_config import AdapterConfig


class MacBookPrivateDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.config = AdapterConfig("fixture", "a"*64, 131072, None,
                                    4000, 2048, 2097152, 300)
        self.args = dict(public_report="public.jsonl", public_sha256="b"*64,
                         cases_path="cases.json", case_sha256="c"*64)
        for name in ("verify_report", "load_cases", "run", "verify"):
            patcher = patch.object(local, name)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.verify_report.return_value = {"report_sha256": "b"*64}
        self.load_cases.return_value = (("synthetic case",), "d"*64)
        self.run.return_value = 0
        self.verify.return_value = {"production_authorized": False}

    def test_new_report_uses_existing_runner_and_verifier(self):
        result = local.diagnose(self.config, **self.args, output="new.jsonl")
        self.assertFalse(result["production_authorized"])
        self.verify_report.assert_called_once_with("public.jsonl", self.config,
                                                   suite=local.SUITES[1])
        self.load_cases.assert_called_once_with("cases.json", "c"*64, self.config)
        self.run.assert_called_once_with(self.config, ("synthetic case",),
                                         "new.jsonl", "d"*64)
        self.verify.assert_called_once_with("new.jsonl", self.config,
                                           ("synthetic case",), "d"*64,
                                           local.ROOT / "penny/qc")

    def test_offline_verification_never_runs_inference(self):
        local.diagnose(self.config, **self.args, report="existing.jsonl")
        self.run.assert_not_called()
        self.verify.assert_called_once()

    def test_different_public_report_stops_before_private_cases(self):
        self.verify_report.return_value = {"report_sha256": "e"*64}
        with self.assertRaises(ValueError):
            local.diagnose(self.config, **self.args, output="new.jsonl")
        self.load_cases.assert_not_called()
        self.run.assert_not_called()

    def test_failed_private_exam_cannot_be_verified_as_pass(self):
        self.run.return_value = 1
        with self.assertRaises(ValueError):
            local.diagnose(self.config, **self.args, output="new.jsonl")
        self.verify.assert_not_called()

    def test_ambiguous_output_is_refused(self):
        for targets in ({}, {"output": "new", "report": "old"}):
            with self.assertRaises(ValueError):
                local.diagnose(self.config, **self.args, **targets)
        self.verify_report.assert_not_called()
        self.run.assert_not_called()
