"""Test the reuse boundary with exact prior response and image identities."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.reuse_print_choices import reusable
from scripts.print_choice_contract import MODEL, CONTEXT


class ReusePrintChoicesTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.identity = {"model": MODEL, "digest": "model", "job_sha256": "job",
                         "report_sha256": "old", "owner_approved": False}
        self.groups = {"a": [{"sha256": "a1"}],
                       "b": [{"sha256": "b1"}, {"sha256": "b2"}]}
        self.write("assignment.json", {**self.identity,
                   "schema": "penny.print-choice-run/v1",
                   "context": CONTEXT, "instructions": "inspect"})
        self.write("result.json", {**self.identity,
                   "schema": "penny.print-choice-result/v1"})
        self.observation(1, "a", ["a1"], "select", 1)
        self.observation(2, "b", ["b1"], "reject", 0)

    def write(self, name, row):
        (self.root / name).write_text(json.dumps(row))

    def observation(self, index, key, hashes, decision, candidate):
        row = {"decision": decision, "candidate": candidate, "reason": "visible evidence"}
        self.write(f"{index:03d}-observation.json",
                   {"asset": key, "candidate_sha256": hashes, "observation": row})
        self.write(f"{index:03d}-response.json",
                   {"model": MODEL, "done": True, "done_reason": "stop",
                    "prompt_eval_count": 100, "eval_count": 20,
                    "message": {"role": "assistant", "content": json.dumps(row)}})

    def reuse(self, *, report="old", instructions="inspect", digest="model"):
        return reusable(self.root, report, "job", digest, instructions, self.groups)

    def test_reuse_selected_unchanged_only(self):
        result = self.reuse()
        self.assertEqual(list(result), ["a"])
        self.assertEqual(result["a"][0]["reused_from_report_sha256"], "old")

    def test_changed_selected_bytes_not_reused(self):
        self.groups["a"][0]["sha256"] = "changed"
        self.assertEqual(self.reuse(), {})

    def test_rejected_unchanged_not_reused(self):
        self.groups["b"].pop()
        self.assertEqual(list(self.reuse()), ["a"])

    def test_wrong_parent_or_model_or_prompt_refused(self):
        for kwargs in ({"report": "wrong"}, {"digest": "wrong"}, {"instructions": "wrong"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.reuse(**kwargs)

    def test_observation_must_match_raw_response(self):
        path = self.root / "001-observation.json"
        row = json.loads(path.read_text())
        row["observation"]["reason"] = "tampered"
        self.write(path.name, row)
        with self.assertRaises(ValueError):
            self.reuse()
