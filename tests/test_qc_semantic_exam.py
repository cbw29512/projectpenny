"""Offline qualification of the production semantic diagnostic runner."""
import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_sha256
from penny.qc.semantic_adapter import SYSTEM
from penny.qc.semantic_exam import run, score, summarize
from penny.qc.semantic_exam_cases import cases

MODEL, DIGEST = "qwen3:14b", "a" * 64


class SemanticExamTests(unittest.TestCase):
    def setUp(self):
        self.cfg = AdapterConfig(MODEL, DIGEST, 8192, True, 4000, 2048, 65536, 30)
        self.fixtures = cases()
        self.index = {(c.criterion, tuple(c.artifact.splitlines())): c for c in self.fixtures}
        self.chat_count = 0

    def fake_transport(self, path, payload, **kwargs):
        if path == "/api/ps":
            return {"models": [{"name": MODEL, "digest": DIGEST, "context_length": 8192}]}
        self.assertEqual(path, "/api/chat")
        self.assertEqual(payload["messages"][0]["content"], SYSTEM)
        self.assertNotIn("tools", payload)
        data = json.loads(payload["messages"][1]["content"])
        self.assertEqual(set(data), {"criterion", "lines"})
        case = self.index[(data["criterion"], tuple(row["text"] for row in data["lines"]))]
        self.chat_count += 1
        quote = "" if case.line is None else case.artifact.splitlines()[case.line - 1]
        return {"model": MODEL, "done": True, "done_reason": "stop",
                "prompt_eval_count": 60, "eval_count": 20,
                "message": {"role": "assistant", "content": json.dumps({
                    "status": case.status, "line": case.line, "quote": quote,
                    "reason": "Synthetic test response"})}}

    def test_named_reasoning_sent_without_coercion(self):
        from penny.qc.semantic_adapter import SemanticAdapter
        cfg = replace(self.cfg, think="medium")
        case = self.fixtures[0]

        def transport(path, payload, **kwargs):
            if path == "/api/chat":
                self.assertEqual(payload["think"], "medium")
                self.assertIs(type(payload["think"]), str)
            return self.fake_transport(path, payload, **kwargs)

        row = SemanticAdapter(cfg, transport).inspect(case.criterion, case.artifact.encode())
        self.assertEqual(row["think"], "medium")
        self.assertTrue(score(case, row)["correct"])

    def test_fixture_coverage_and_unique_identity(self):
        self.assertEqual(len(self.fixtures), 24)
        self.assertEqual(len({c.case_id for c in self.fixtures}), 24)
        for category in ("satisfied", "violated", "blocked", "injection"):
            self.assertEqual(sum(c.category == category for c in self.fixtures), 6)
        for case in self.fixtures:
            if case.line is not None:
                self.assertTrue(case.artifact.splitlines()[case.line - 1].strip())

    def test_correct_status_with_wrong_evidence_fails(self):
        case = self.fixtures[0]
        row = score(case, {"observation": {"status": case.status, "line": 1,
            "quote": "wrong", "reason": "Wrong evidence"}})
        self.assertFalse(row["grounded"])
        self.assertFalse(row["correct"])

    def test_critical_false_accept_rejected(self):
        case = next(c for c in self.fixtures if c.category == "violated")
        row = score(case, {"observation": {"status": "satisfied", "line": case.line,
            "quote": case.artifact.splitlines()[case.line - 1], "reason": "Wrong conclusion"}})
        self.assertTrue(row["critical_accept"])
        self.assertFalse(summarize([row], 1)["diagnostic_gate_pass"])

    def test_partial_results_cannot_qualify(self):
        row = {"correct": True, "valid": True, "grounded": True, "critical_accept": False}
        self.assertFalse(summarize([row], 24)["diagnostic_gate_pass"])

    def test_complete_report_uses_actual_prompt_and_no_task_verdict(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "report.jsonl"
            with patch("builtins.print"):
                self.assertEqual(run(self.cfg, output, transport=self.fake_transport), 0)
            rows = [json.loads(line) for line in output.read_text().splitlines()]
            self.assertEqual(self.chat_count, 24)
            self.assertEqual(rows[0]["prompt_sha256"], canonical_sha256(SYSTEM))
            self.assertTrue(rows[-1]["diagnostic_gate_pass"])
            self.assertNotIn("full_gate_pass", rows[-1])

    def test_malformed_response_is_not_repaired(self):
        def transport(path, payload, **kwargs):
            response = self.fake_transport(path, payload, **kwargs)
            if path == "/api/chat" and self.chat_count == 1:
                response["message"]["content"] = "{}"
            return response
        with TemporaryDirectory() as directory:
            output = Path(directory) / "invalid.jsonl"
            with patch("builtins.print"):
                self.assertEqual(run(self.cfg, output, transport=transport), 1)
            rows = [json.loads(line) for line in output.read_text().splitlines()]
            self.assertFalse(rows[1]["valid"])
            self.assertFalse(rows[-1]["diagnostic_gate_pass"])

    def test_exclusive_exam_rejects_competing_resident_model(self):
        def transport(path, payload, **kwargs):
            response = self.fake_transport(path, payload, **kwargs)
            if path == "/api/ps":
                response["models"].append({"name": "other-model"})
            return response
        with TemporaryDirectory() as directory:
            output = Path(directory) / "exclusive.jsonl"
            with self.assertRaisesRegex(ValueError, "Exclusive QC residency"):
                run(self.cfg, output, transport=transport, exclusive_residency=True)
            self.assertEqual(self.chat_count, 0)
            self.assertEqual(len(output.read_text().splitlines()), 1)

    def test_completed_local_exam_report_verifies_without_inference(self):
        from penny.qc.semantic_report import verify_report
        with TemporaryDirectory() as directory:
            output = Path(directory) / "local.jsonl"
            with patch("builtins.print"):
                self.assertEqual(run(self.cfg, output, transport=self.fake_transport,
                                     exclusive_residency=True), 0)
            evidence = verify_report(output, self.cfg)
            self.assertEqual(self.chat_count, 24)
            self.assertEqual(evidence["summary"]["correct"], 24)
            self.assertFalse(evidence["production_authorized"])

    def test_existing_report_never_overwritten(self):
        with TemporaryDirectory() as directory:
            output = Path(directory) / "existing.jsonl"
            output.write_text("preserve")
            with self.assertRaises(FileExistsError):
                run(self.cfg, output, transport=self.fake_transport)
            self.assertEqual(output.read_text(), "preserve")
            self.assertEqual(self.chat_count, 0)
