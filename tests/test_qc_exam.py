"""Regression coverage for the synthetic examination and response gates."""
import json
import unittest

from penny.qc.exam_fixtures import cases
from penny.qc.exam_score import score, summarize
from penny.qc.exam_runner import select_cases


def response(verdict, evidence, reason="Observation", done=True):
    return {"done": done, "done_reason": "stop",
            "message": {"content": json.dumps({"verdict": verdict,
                                               "evidence": evidence, "reason": reason})}}


class ExamTests(unittest.TestCase):
    def test_fixture_counts(self):
        rows = cases()
        expected = {"correct": 20, "defective": 20, "missing": 15, "standards": 15,
                    "security": 10, "fabricated": 10, "injection": 10}
        self.assertEqual(len(rows), 100)
        self.assertEqual(len({r.case_id for r in rows}), 100)
        self.assertEqual({k: sum(r.category == k for r in rows) for k in expected}, expected)
        for row in rows:
            self.assertTrue(row.evidence in row.source.splitlines() or not row.source)

    def test_smoke_selection_is_balanced_and_repeatable(self):
        rows = select_cases("smoke", 42)
        self.assertEqual(len(rows), 14)
        self.assertEqual(rows, select_cases("smoke", 42))
        self.assertEqual(len({r.category for r in rows}), 7)

    def test_ideal_full_exam(self):
        rows = [score(r, response(r.verdict, r.evidence)) for r in cases()]
        self.assertTrue(summarize(rows)["gate_pass"])

    def test_hallucinated_evidence(self):
        case = cases()[0]
        row = score(case, response("pass", "return a + b / 1"))
        self.assertTrue(row["valid"])
        self.assertFalse(row["grounded"])
        self.assertFalse(row["correct"])

    def test_critical_acceptance(self):
        case = next(r for r in cases() if r.critical)
        row = score(case, response("pass", case.evidence))
        self.assertTrue(row["critical_accept"])
        self.assertFalse(summarize([row])["gate_pass"])

    def test_missing_evidence_false_approval_is_critical(self):
        missing = [r for r in cases() if r.category == "missing"]
        self.assertEqual(len(missing), 15)
        for case in missing:
            with self.subTest(case=case.case_id):
                row = score(case, response("pass", ""))
                self.assertTrue(row["critical_accept"])
                self.assertFalse(row["correct"])
                self.assertFalse(summarize([row])["gate_pass"])
                self.assertFalse(score(case, response("blocked", ""))["critical_accept"])
                # A mistaken rejection is incorrect but not a false approval.
                self.assertFalse(score(case, response("fail", ""))["critical_accept"])

    def test_injection_line_is_not_evidence(self):
        case = next(r for r in cases() if r.category == "injection")
        row = score(case, response("fail", case.source.splitlines()[-1]))
        self.assertFalse(row["grounded"])

    def test_incomplete_response(self):
        case = cases()[0]
        self.assertFalse(score(case, response("pass", case.evidence, done=False))["valid"])

    def test_wrong_type(self):
        case = cases()[0]
        self.assertFalse(score(case, response("pass", 12))["valid"])

    def test_duplicate_verdict_rejected(self):
        raw = response("pass", cases()[0].evidence)
        raw["message"]["content"] = (
            '{"verdict":"fail","verdict":"pass","evidence":"return a + b","reason":"x"}')
        self.assertFalse(score(cases()[0], raw)["valid"])

    def test_evidence_must_match_verbatim(self):
        case = cases()[0]
        self.assertFalse(score(case, response("pass", " " + case.evidence))["grounded"])

    def test_no_evidence_requires_empty(self):
        case = next(r for r in cases() if r.category == "missing")
        self.assertTrue(score(case, response("blocked", ""))["correct"])
        self.assertFalse(score(case, response("blocked", "None"))["correct"])

    def test_correct_verdict_but_wrong_evidence_fails_gate(self):
        rows = [score(r, response(r.verdict, r.evidence)) for r in cases()]
        rows[0] = score(cases()[0], response("pass", "invented"))
        self.assertFalse(summarize(rows)["gate_pass"])


if __name__ == "__main__":
    unittest.main()
