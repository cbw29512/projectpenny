"""Validate private case controls without calling Ollama."""
from hashlib import sha256
from dataclasses import replace
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from penny.qc.adapter_config import AdapterConfig
from penny.qc.semantic_exam_cases import cases

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from qc_private_acceptance_cases import load_cases


class PrivateAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.cfg = AdapterConfig("fixture", "a"*64, 8192, "high", 16384, 4096,
                                 65536, 30, temperature=0.2)
        self.packet = {"schema": "penny.qc-private-acceptance/v1",
                       "adjudicator": "synthetic test", "cases": [
            {"case_id": f"private-{i}", "domain": "bible-puzzles" if i%2 else "coloring-books",
             "criterion": f"Check synthetic criterion {i}.",
             "artifact": f"Fixture {i}" + ("\nAdditional text"*33 if i < 2 else ""),
             "status": ("satisfied", "violated", "blocked")[i%3],
             "line": None if i%3 == 2 else 1, "source_ref": f"fixture-{i}"}
            for i in range(12)]}

    def load(self, wrong_hash=False):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"cases.json"
            raw = json.dumps(self.packet).encode()
            path.write_bytes(raw)
            return load_cases(path, "0"*64 if wrong_hash else sha256(raw).hexdigest(), self.cfg)

    def test_valid_private_packet(self):
        rows, digest = self.load()
        self.assertEqual(len(rows), 12)
        self.assertEqual(len(digest), 64)

    def test_changed_bytes_rejected(self):
        with self.assertRaises(ValueError):
            self.load(wrong_hash=True)

    def test_public_case_rejected(self):
        case = cases()[0]
        self.packet["cases"][0].update(criterion=case.criterion, artifact=case.artifact)
        with self.assertRaises(ValueError):
            self.load()

    def test_missing_large_artifacts_rejected(self):
        for row in self.packet["cases"]:
            row["artifact"] = row["artifact"].splitlines()[0]
        with self.assertRaises(ValueError):
            self.load()

    def test_complete_numbered_prompt_budget_checked_before_inference(self):
        # Raw text fits but the full numbered prompt with instructions does not.
        self.cfg = replace(self.cfg, max_prompt_bytes=4000)
        self.assertLess(len(self.packet["cases"][0]["artifact"].encode()), 4000)
        with self.assertRaisesRegex(ValueError, "Prompt exceeds byte budget"):
            self.load()

    def test_boolean_evidence_line_rejected(self):
        self.packet["cases"][0]["line"] = True
        with self.assertRaises(ValueError):
            self.load()
