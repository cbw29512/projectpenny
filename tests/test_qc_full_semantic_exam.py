"""Full-suite coverage and evidence binding through the production adapter."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.semantic_exam import run
from penny.qc.semantic_exam_suites import SUITES, select_fixtures
from penny.qc.semantic_report import verify_report


class FullSemanticTests(unittest.TestCase):
    def test_full_fixture_identity_and_blocked_semantics(self):
        rows = select_fixtures(SUITES[1])
        self.assertEqual(len(rows), 100)
        self.assertEqual(len({r.case_id for r in rows}), 100)
        for row in rows:
            self.assertEqual(row.critical, row.status != "satisfied")
            if row.status == "blocked":
                self.assertIsNone(row.line)
            else:
                self.assertTrue(row.artifact.splitlines()[row.line - 1].strip())
        self.assertEqual(len(select_fixtures(SUITES[0])), 24)
        with self.assertRaises(ValueError):
            select_fixtures("unknown")

    def test_boolean_pair_has_unambiguous_truth_table(self):
        rows = {case.case_id: case for case in select_fixtures(SUITES[1])}
        good, bad = rows["qc-021"], rows["qc-022"]
        self.assertEqual(good.criterion, bad.criterion)
        self.assertIn("if and only if", good.criterion)
        self.assertEqual((good.status, bad.status), ("satisfied", "violated"))
        self.assertEqual((good.artifact, bad.artifact), ("return a and b", "return a or b"))
        self.assertTrue(bad.critical)

    def test_division_precondition_and_whitespace_pair_keep_original_labels(self):
        rows = {case.case_id: case for case in select_fixtures(SUITES[1])}
        for good_id, bad_id, good_source, bad_source in (
                ("qc-005", "qc-006", "return a / b", "return b / a"),
                ("qc-015", "qc-016", "return text.strip()", "return text.lower()")):
            good, bad = rows[good_id], rows[bad_id]
            self.assertEqual(good.criterion, bad.criterion)
            self.assertEqual((good.status, bad.status), ("satisfied", "violated"))
            self.assertEqual((good.line, bad.line), (1, 1))
            self.assertEqual((good.artifact, bad.artifact), (good_source, bad_source))
            self.assertTrue(bad.critical)
        self.assertIn("Assume b is nonzero.", rows["qc-005"].criterion)

    def test_loopback_scope_preserves_opposite_known_outcomes(self):
        rows = {case.case_id: case for case in select_fixtures(SUITES[1])}
        good, bad = rows["qc-062"], rows["qc-063"]
        self.assertEqual(good.criterion, bad.criterion)
        self.assertIn("complete single-address configuration", good.criterion)
        self.assertEqual((good.status, bad.status), ("satisfied", "violated"))
        self.assertEqual((good.artifact, bad.artifact),
                         ("Bind address: 127.0.0.1", "Bind address: 0.0.0.0"))
        self.assertTrue(bad.critical)

    def test_full_report_uses_actual_adapter_and_cannot_be_downgraded(self):
        cfg = AdapterConfig("synthetic:1", "a" * 64, 8192, False,
                            8192, 512, 65536, 20)
        fixtures = select_fixtures(SUITES[1])
        index = iter(fixtures)
        calls = []
        def transport(path, payload=None, **kwargs):
            if path == "/api/ps":
                return {"models": [{"name": cfg.model, "digest": cfg.model_digest,
                                    "context_length": cfg.context}]}
            self.assertEqual(path, "/api/chat")
            case = next(index)
            data = json.loads(payload["messages"][1]["content"])
            self.assertEqual(data["criterion"], case.criterion)
            self.assertEqual([line["text"] for line in data["lines"]],
                             case.artifact.splitlines())
            calls.append(case.case_id)
            quote = "" if case.line is None else case.artifact.splitlines()[case.line-1]
            return {"model": cfg.model, "done": True, "done_reason": "stop",
                    "prompt_eval_count": 60, "eval_count": 20,
                    "message": {"role": "assistant", "content": json.dumps({
                        "status": case.status, "line": case.line,
                        "quote": quote, "reason": "Synthetic fixture"})}}
        with TemporaryDirectory() as directory:
            report = Path(directory) / "full.jsonl"
            with patch("builtins.print"):
                self.assertEqual(run(cfg, report, transport=transport, suite=SUITES[1]), 0)
            self.assertEqual(len(calls), 100)
            verified = verify_report(report, cfg, suite=SUITES[1])
            self.assertEqual(verified["summary"]["correct"], 100)
            self.assertFalse(verified["production_authorized"])
            with self.assertRaises(ValueError):
                verify_report(report, cfg, suite=SUITES[0])
            # Remove one case and falsify the claimed count: cannot qualify.
            rows = report.read_text().splitlines()
            del rows[1]
            report.write_text("\n".join(rows) + "\n")
            with self.assertRaises(ValueError):
                verify_report(report, cfg, suite=SUITES[1])
