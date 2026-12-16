"""Vision draft choices: strict response checks and real hash-bound selection."""
import json
import unittest

from scripts.print_choice_contract import MODEL, parse_reply, reconcile


def reply(decision="select", candidate=1, reason="Visible clean outlines"):
    return {"model": MODEL, "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": json.dumps(
                {"decision": decision, "candidate": candidate, "reason": reason})}}


class PrintChoiceTests(unittest.TestCase):
    def setUp(self):
        self.evidence = {"integrity_pass": True, "job_sha256": "job",
                         "report_sha256": "report", "candidates": [
                             {"asset": "a", "sha256": "a1"},
                             {"asset": "b", "sha256": "b1"},
                             {"asset": "b", "sha256": "b2"}]}

    def observations(self, first=None, second=None):
        return [{"asset": "a", "candidate_sha256": ["a1"],
                 "observation": first or parse_reply(reply(), 1)},
                {"asset": "b", "candidate_sha256": ["b1", "b2"],
                 "observation": second or parse_reply(reply(candidate=2), 2)}]

    def test_exact_choices(self):
        result = reconcile(self.evidence, self.observations())
        self.assertEqual(result["choices"]["choices"],
                         [{"asset": "a", "sha256": "a1"}, {"asset": "b", "sha256": "b2"}])
        self.assertEqual(result["choices"]["report_sha256"], "report")
        self.assertEqual(result["repair_assets"], [])
        self.assertEqual(result["blocked_assets"], [])

    def test_only_rejected_asset_repaired(self):
        result = reconcile(self.evidence, self.observations(first=parse_reply(reply("reject", 0), 1)))
        self.assertIsNone(result["choices"])
        self.assertEqual(result["repair_assets"], ["a"])
        self.assertEqual(result["blocked_assets"], [])

    def test_exhausted_alternate_blocks(self):
        result = reconcile(self.evidence, self.observations(second=parse_reply(reply("reject", 0), 2)))
        self.assertIsNone(result["choices"])
        self.assertEqual(result["repair_assets"], [])
        self.assertEqual(result["blocked_assets"], ["b"])

    def test_uncertainty_never_repaired_or_selected(self):
        result = reconcile(self.evidence, self.observations(first=parse_reply(reply("blocked", 0), 1)))
        self.assertEqual(result["blocked_assets"], ["a"])
        self.assertIsNone(result["choices"])

    def test_invalid_choice(self):
        for decision, candidate in (("select", 0), ("select", 2), ("select", True),
                                    ("reject", 1), ("approve", 1), ("blocked", -1)):
            with self.subTest(decision=decision, candidate=candidate), self.assertRaises(ValueError):
                parse_reply(reply(decision, candidate), 1)

    def test_wrong_model_or_truncated_reply(self):
        for change in ({"model": "other"}, {"done": False}, {"done_reason": "length"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse_reply({**reply(), **change}, 1)

    def test_stale_candidate_hashes(self):
        rows = self.observations()
        rows[1]["candidate_sha256"].reverse()
        with self.assertRaises(ValueError):
            reconcile(self.evidence, rows)

    def test_incomplete_and_duplicate_observations(self):
        rows = self.observations()
        for bad in (rows[:1], [rows[0], rows[0]], rows[::-1]):
            with self.assertRaises(ValueError):
                reconcile(self.evidence, bad)
