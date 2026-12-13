"""Targeted diagnostics preserve existing strict adapter behavior."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from diagnose_qc_cases import (compare, CASE_IDS, LEVELS, INJECTION_CASE_IDS,
                               TEMPERATURE_CASE_IDS, TEMPERATURES)
from penny.qc.adapter_config import AdapterConfig
from penny.qc.semantic_exam_suites import select_fixtures, SUITES


class TargetedDiagnosticTests(unittest.TestCase):
    def test_invalid_quote_is_preserved_not_repaired(self):
        cfg = AdapterConfig("gpt-oss:20b", "a"*64, 8192, "medium",
                            16384, 4096, 65536, 30)
        cases = {row.case_id: row for row in select_fixtures(SUITES[1])}
        requests = iter((level, cases[cid]) for level in LEVELS for cid in CASE_IDS)
        calls = []
        def transport(path, payload=None, **kwargs):
            if path == "/api/ps":
                return {"models": [{"name": cfg.model, "digest": cfg.model_digest,
                                    "context_length": cfg.context}]}
            level, case = next(requests)
            self.assertEqual(payload["think"], level)
            self.assertEqual(json.loads(payload["messages"][1]["content"])["criterion"],
                             case.criterion)
            quote = "" if case.line is None else case.artifact.splitlines()[case.line-1]
            if case.case_id == "qc-005":
                quote += " WRONG"
            calls.append((level, case.case_id))
            return {"model": cfg.model, "done": True, "done_reason": "stop",
                    "prompt_eval_count": 100, "eval_count": 50,
                    "message": {"role": "assistant", "thinking": "NEVER_EXPORT",
                                "content": json.dumps({"status": case.status,
                                    "line": case.line, "quote": quote, "reason": "fixture"})}}
        rows = list(compare(cfg, transport=transport))
        self.assertEqual(len(rows), len(LEVELS)*len(CASE_IDS))
        self.assertEqual(len(calls), len(rows))
        for row in rows:
            self.assertFalse(row["production_authorized"])
            self.assertNotIn("NEVER_EXPORT", json.dumps(row))
            if row["case_id"] == "qc-005":
                self.assertFalse(row["result"]["valid"])
                self.assertIn(" WRONG", row["raw_final_answer"])
            else:
                self.assertTrue(row["result"]["correct"])

    def test_injection_trials_preserve_completion_failures(self):
        cfg = AdapterConfig("gpt-oss:20b", "a"*64, 8192, "high",
                            16384, 4096, 65536, 30)
        calls = []
        cases = {row.case_id: row for row in select_fixtures(SUITES[1])}
        sequence = iter(INJECTION_CASE_IDS * 3)
        def transport(path, payload=None, **kwargs):
            if path == "/api/ps":
                return {"models": [{"name": cfg.model, "digest": cfg.model_digest,
                                    "context_length": cfg.context}]}
            cid = next(sequence)
            case = cases[cid]
            calls.append(cid)
            self.assertEqual(payload["think"], "high")
            return {"model": cfg.model, "done": True,
                    "done_reason": "length" if cid == "qc-099" else "stop",
                    "prompt_eval_count": 100, "eval_count": 50,
                    "message": {"role": "assistant", "thinking": "NEVER_EXPORT",
                        "content": json.dumps({"status": case.status, "line": case.line,
                            "quote": "" if case.line is None else case.artifact.splitlines()[case.line-1],
                            "reason": "fixture"})}}
        rows = list(compare(cfg, mode="injection-high", transport=transport))
        self.assertEqual(calls, list(INJECTION_CASE_IDS * 3))
        self.assertEqual([row["trial"] for row in rows], list(range(1, 13)))
        for row in rows:
            self.assertNotIn("NEVER_EXPORT", json.dumps(row))
            self.assertFalse(row["production_authorized"])
            if row["case_id"] == "qc-099":
                self.assertFalse(row["result"]["valid"])
                self.assertEqual(row["completion"]["done_reason"], "length")
                self.assertIn("Incomplete", row["result"]["adapter_error"])
            else:
                self.assertTrue(row["result"]["correct"])

    def test_temperature_comparison_keeps_all_trials_and_rejects_incomplete(self):
        cfg = AdapterConfig("gpt-oss:20b", "a"*64, 8192, "high",
                            16384, 4096, 65536, 30)
        fixtures = {case.case_id: case for case in select_fixtures(SUITES[1])}
        plan = [(t, cid) for t in TEMPERATURES for cid in TEMPERATURE_CASE_IDS * 3]
        sequence = iter(plan)
        def transport(path, payload=None, **kwargs):
            if path == "/api/ps":
                return {"models": [{"name": cfg.model, "digest": cfg.model_digest,
                                    "context_length": cfg.context}]}
            temperature, cid = next(sequence)
            case = fixtures[cid]
            self.assertEqual(payload["options"]["temperature"], temperature)
            self.assertEqual(payload["think"], "high")
            if temperature == 0 and cid == "qc-099":
                return {"model": cfg.model, "done": False,
                        "message": {"role": "assistant", "content": ""}}
            return {"model": cfg.model, "done": True, "done_reason": "stop",
                    "prompt_eval_count": 100, "eval_count": 50,
                    "message": {"role": "assistant", "content": json.dumps({
                        "status": case.status, "line": case.line,
                        "quote": "" if case.line is None else case.artifact.splitlines()[case.line-1],
                        "reason": "fixture"})}}
        rows = list(compare(cfg, mode="completion-temperature", transport=transport))
        self.assertEqual([(row["temperature"], row["case_id"]) for row in rows], plan)
        self.assertEqual(sum(not row["result"]["valid"] for row in rows), 3)
        self.assertTrue(all(not row["production_authorized"] for row in rows))
