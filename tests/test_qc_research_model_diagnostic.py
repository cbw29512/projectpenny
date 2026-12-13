"""Synthetic transport tests, no real inference or production authority."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from dataclasses import replace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from diagnose_nucbox_research_model import run, FIXTURES
from penny.qc.adapter_config import AdapterConfig
from penny.runtime.proposal_source_review import PROPOSAL_FIELDS


class ResearchDiagnosticTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name)/"research.jsonl"
        self.cfg = AdapterConfig("fixture", "a"*64, 65536, None, 20000, 4096, 2097152, 300)
        self.chats = 0
        self.bad_quote = False

    def transport(self, path, payload, **kwargs):
        if path == "/api/ps":
            return {"models": [{"name": self.cfg.model, "digest": self.cfg.model_digest,
                                "context_length": self.cfg.context}]}
        self.assertEqual(path, "/api/chat")
        self.assertNotIn("tools", payload)
        self.assertNotIn("ab"*32, payload["messages"][0]["content"])
        sources = FIXTURES[self.chats][1]
        self.chats += 1
        row = {"proposal": {key: "Synthetic experiment only" for key in PROPOSAL_FIELDS},
               "research_claims": [{"source_id": f"s-{i}", "quote": s}
                                   for i, s in enumerate(sources, 1)]}
        if self.bad_quote:
            row["research_claims"][0]["quote"] = "Invented quotation"
        return {"model": self.cfg.model, "done": True, "done_reason": "stop",
                "prompt_eval_count": 100, "eval_count": 50,
                "message": {"role": "assistant", "content": json.dumps(row)}}

    def diagnose(self, config=None):
        return run(self.cfg if config is None else config, self.output,
                   transport=self.transport, clock=lambda: 1000)

    def test_all_cases_use_existing_checker_without_granting_authority(self):
        summary = self.diagnose()
        self.assertTrue(summary["diagnostic_pass"])
        self.assertFalse(summary["production_authorized"])
        self.assertEqual(self.chats, len(FIXTURES))
        rows = [json.loads(line) for line in self.output.read_text().splitlines()]
        self.assertEqual(len(rows), len(FIXTURES)+2)
        self.assertTrue(all(row["passed"] for row in rows[1:-1]))

    def test_fabricated_quotes_fail_and_are_retained(self):
        self.bad_quote = True
        summary = self.diagnose()
        self.assertFalse(summary["diagnostic_pass"])
        self.assertEqual(summary["passed"], 0)
        rows = [json.loads(line) for line in self.output.read_text().splitlines()]
        self.assertTrue(all(row["findings"] for row in rows[1:-1]))

    def test_insufficient_resident_context_stops_before_chat(self):
        with self.assertRaisesRegex(ValueError, "65536"):
            self.diagnose(replace(self.cfg, context=8192))
        self.assertEqual(self.chats, 0)

    def test_wrong_digest_stops_before_chat(self):
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.diagnose(replace(self.cfg, model_digest="b"*64))
        self.assertEqual(self.chats, 0)

    def test_existing_report_cannot_be_overwritten(self):
        self.output.write_text("original")
        with self.assertRaises(FileExistsError):
            self.diagnose()
        self.assertEqual(self.chats, 0)
        self.assertEqual(self.output.read_text(), "original")
