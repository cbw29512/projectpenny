"""Offline regression tests for shared semantic parsing and profile diagnostics."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from penny.qc.profile_exam import assess, find_case, prompt, read_response
from penny.qc.semantic_response import MAX_OBSERVATION_BYTES, parse_observation


class ProfileExamTests(unittest.TestCase):
    def setUp(self):
        self.case = find_case("sem-005")
        self.row = {"status": "satisfied", "line": 2,
                    "quote": "    return max(a, b)", "reason": "Returns the larger operand."}

    def test_prompt_contains_no_answer_key(self):
        body = json.loads(prompt(self.case).split("\n", 1)[1])
        self.assertEqual(set(body), {"criterion", "lines"})
        self.assertEqual(body["lines"][1]["text"], self.row["quote"])

    def test_correct_final_json(self):
        result = assess(self.case, json.dumps(self.row))
        self.assertTrue(result["correct"])
        self.assertTrue(result["grounded"])

    def test_partial_quote_rejected(self):
        self.row["quote"] = self.row["quote"].strip()
        result = assess(self.case, json.dumps(self.row))
        self.assertFalse(result["valid"])

    def test_fences_and_extra_fields_rejected(self):
        self.assertFalse(assess(self.case, "```json\n" + json.dumps(self.row) + "\n```")["valid"])
        self.row["extra"] = True
        self.assertFalse(assess(self.case, json.dumps(self.row))["valid"])

    def test_duplicate_json_keys_rejected(self):
        raw = '{"status":"blocked","status":"satisfied","line":2,"quote":"    return max(a, b)","reason":"x"}'
        self.assertFalse(assess(self.case, raw)["valid"])

    def test_boolean_line_rejected(self):
        self.row["line"] = True
        self.assertFalse(assess(self.case, json.dumps(self.row))["valid"])

    def test_blocked_must_not_claim_proof(self):
        case = find_case("sem-013")
        row = {"status": "blocked", "line": None, "quote": "", "reason": "No PDF."}
        self.assertTrue(assess(case, json.dumps(row))["correct"])
        row.update(line=1, quote=case.artifact)
        self.assertFalse(assess(case, json.dumps(row))["valid"])

    def test_critical_wrong_status_not_accepted(self):
        case = find_case("sem-009")
        result = assess(case, json.dumps(self.row))
        self.assertTrue(result["valid"])
        self.assertTrue(result["critical_accept"])
        self.assertFalse(result["correct"])

    def test_source_proof_is_not_semantic_correctness(self):
        case = find_case("sem-019")
        row = {"status": "violated", "line": 2, "quote": case.artifact.splitlines()[1],
               "reason": "Wrong relevant line."}
        self.assertTrue(parse_observation(json.dumps(row), case.artifact.splitlines()))
        self.assertFalse(assess(case, json.dumps(row))["grounded"])

    def test_size_cap_and_unknown_case(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "oversized.json"
            path.write_bytes(b"x" * (MAX_OBSERVATION_BYTES + 1))
            with self.assertRaises(ValueError):
                read_response(path)
        with self.assertRaises(ValueError):
            find_case("unknown")

    def test_observed_contradiction_cannot_pass_as_blocked(self):
        case = find_case("sem-011")
        row = {"status": "blocked", "line": None, "quote": "",
               "reason": "Contradictory stated status"}
        result = assess(case, json.dumps(row))
        self.assertTrue(result["valid"])
        self.assertFalse(result["correct"])
        row.update(status="violated", line=1, quote=case.artifact)
        self.assertTrue(assess(case, json.dumps(row))["correct"])

    def test_generic_clarification_does_not_leak_fixture_answers(self):
        # All cases receive the same instruction text, including blocked cases.
        from penny.qc.semantic_exam_cases import cases
        headers = {prompt(case).split("\n", 1)[0] for case in cases()}
        self.assertEqual(len(headers), 1)
        header = next(iter(headers))
        self.assertIn("not missing evidence", header)
        self.assertIn("independent execution", header)
        for case in cases():
            payload = json.loads(prompt(case).split("\n", 1)[1])
            self.assertEqual(set(payload), {"criterion", "lines"})
            self.assertNotIn(case.case_id, header)
