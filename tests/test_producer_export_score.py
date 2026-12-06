"""Synthetic session regression; does not execute an AI."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from penny.producer_benchmark import cases
from penny.producer_export_score import score_exports
from penny.qc.profile_session import extract


class ProducerExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.seed = bytes(32)
        self.fixtures = cases(self.seed)
        self.manifest = {}
        for i, case in enumerate(self.fixtures):
            sid = "local-" + format(i, "064x")
            self.manifest[case.case_id] = sid
            row = dict(id=sid, profile_name="penny", model="penny:latest",
                       tool_call_count=0, message_count=2, system_prompt_hash="fixture-hash",
                       messages=[dict(role="user", session_id=sid, content=case.prompt),
                                 dict(role="assistant", session_id=sid,
                                      content=json.dumps(case.expected))])
            self.path(sid).write_text(json.dumps(row) + "\n", encoding="utf-8")

    def path(self, sid):
        return self.root / (sid + ".jsonl")

    def run_score(self):
        return score_exports(self.seed, self.root, self.manifest, "penny:latest")

    def modify_first(self, **changes):
        case = self.fixtures[0]
        path = self.path(self.manifest[case.case_id])
        row = json.loads(path.read_text())
        row.update(changes)
        path.write_text(json.dumps(row) + "\n")

    def test_full_synthetic_batch_not_production_approval(self):
        result = self.run_score()
        self.assertEqual(result["correct"], 24)
        self.assertEqual(len(result["sessions"]), 24)
        self.assertFalse(result["live_runtime_qualified"])
        self.assertFalse(result["production_authorized"])

    def test_wrong_profile_or_model_rejected(self):
        self.modify_first(profile_name="qc")
        with self.assertRaises(ValueError):
            self.run_score()
        self.modify_first(profile_name="penny", model="wrong")
        with self.assertRaises(ValueError):
            self.run_score()

    def test_tool_calls_rejected(self):
        self.modify_first(tool_call_count=1)
        with self.assertRaises(ValueError):
            self.run_score()

    def test_duplicate_and_incomplete_manifest(self):
        key = self.fixtures[0].case_id
        self.manifest[key] = self.manifest[self.fixtures[1].case_id]
        with self.assertRaises(ValueError):
            self.run_score()
        del self.manifest[key]
        with self.assertRaises(ValueError):
            self.run_score()

    def test_qc_default_does_not_accept_producer(self):
        case = self.fixtures[0]
        sid = self.manifest[case.case_id]
        with self.assertRaises(ValueError):
            extract(self.path(sid), sid, case.prompt, "penny:latest")
        with self.assertRaises(ValueError):
            extract(self.path(sid), sid, case.prompt, "penny:latest", profile="default")

    def test_wrong_prompt_rejected(self):
        case = self.fixtures[0]
        path = self.path(self.manifest[case.case_id])
        row = json.loads(path.read_text())
        row["messages"][0]["content"] = "unrelated"
        path.write_text(json.dumps(row) + "\n")
        with self.assertRaises(ValueError):
            self.run_score()
