"""Synthetic integration regression; never evidence of actual model acceptance."""
from functools import partial
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import diagnose_macbook_qc_private as local
from qc_private_acceptance_cases import load_cases
from run_qc_private_acceptance import run as private_run
from penny.qc.adapter_config import AdapterConfig
from penny.qc.semantic_exam import run as public_run
from penny.qc.semantic_exam_suites import SUITES, select_fixtures


class LocalPrivatePipelineTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cfg = AdapterConfig("synthetic:1", "a"*64, 131072, None,
                                 16384, 2048, 2097152, 300)
        self.public_cfg = replace(self.cfg, max_prompt_bytes=4000)
        self.calls = 0
        self.cases_path = self.root/"cases.json"
        # Indexed fixtures exercise the explicit representative allowance.
        # They are deliberately artificial, not the owner's independent packet.
        packet = {"schema": "penny.qc-private-acceptance/v1",
                  "adjudicator": "synthetic regression only", "cases": [
            {"case_id": f"fixture-{i}", "domain": "comics" if i%2 else "dnd",
             "criterion": f"Synthetic criterion {i}",
             "artifact": f"Sample {i}" + ("\nx"*33 if i < 2 else ""),
             "status": ("satisfied", "violated", "blocked")[i%3],
             "line": None if i%3 == 2 else 1, "source_ref": "synthetic"}
            for i in range(12)]}
        raw = json.dumps(packet).encode()
        self.cases_path.write_bytes(raw)
        self.case_sha = sha256(raw).hexdigest()
        self.cases, _ = load_cases(self.cases_path, self.case_sha, self.cfg)
        self.public = self.root/"public.jsonl"
        with patch("builtins.print"):
            self.assertEqual(public_run(self.public_cfg, self.public,
                transport=self.transport(select_fixtures(SUITES[1])),
                suite=SUITES[1], exclusive_residency=True), 0)
        self.args = dict(public_report=self.public,
                         public_sha256=sha256(self.public.read_bytes()).hexdigest(),
                         cases_path=self.cases_path, case_sha256=self.case_sha)

    def transport(self, cases, *, wrong=False):
        pending = iter(cases)

        def fake(path, payload=None, **kwargs):
            if path == "/api/ps":
                return {"models": [{"name": self.cfg.model, "digest": self.cfg.model_digest,
                                    "context_length": self.cfg.context}]}
            self.assertEqual(path, "/api/chat")
            case = next(pending)
            data = json.loads(payload["messages"][1]["content"])
            self.assertEqual(data["criterion"], case.criterion)
            self.assertEqual([row["text"] for row in data["lines"]], case.artifact.splitlines())
            self.assertNotIn("tools", payload)
            self.calls += 1
            reply = {"status": case.status, "line": case.line, "reason": "Synthetic result"}
            if "quote" in payload["format"]["required"]:
                reply["quote"] = "" if case.line is None else case.artifact.splitlines()[case.line-1]
            if wrong and case.line is not None:
                reply["status"] = "violated" if case.status == "satisfied" else "satisfied"
            return {"model": self.cfg.model, "done": True, "done_reason": "stop",
                    "prompt_eval_count": 60, "eval_count": 20,
                    "message": {"role": "assistant", "content": json.dumps(reply)}}
        return fake

    def test_complete_pipeline_and_offline_reverification(self):
        output = self.root/"private.jsonl"
        with patch.object(local, "run", side_effect=partial(
                private_run, transport=self.transport(self.cases))), patch("builtins.print"):
            result = local.diagnose(self.cfg, **self.args, output=output)
        self.assertEqual(result["summary"]["correct"], 12)
        header = json.loads(output.read_text().splitlines()[0])
        self.assertEqual(header["config"]["max_prompt_bytes"], 16384)
        with self.assertRaises(ValueError):
            local.diagnose(replace(self.cfg, max_prompt_bytes=8192), **self.args, report=output)
        self.assertFalse(result["production_authorized"])
        self.assertEqual(self.calls, 112)
        with patch.object(local, "run") as runner:
            again = local.diagnose(self.cfg, **self.args, report=output)
            runner.assert_not_called()
        self.assertEqual(result, again)
        # A changed case score cannot be hidden by the original summary.
        rows = output.read_text().splitlines()
        row = json.loads(rows[1])
        row["correct"] = False
        rows[1] = json.dumps(row)
        output.write_text("\n".join(rows)+"\n")
        with self.assertRaises(ValueError):
            local.diagnose(self.cfg, **self.args, report=output)

    def test_failed_cases_retained_without_acceptance(self):
        output = self.root/"failed.jsonl"
        with patch.object(local, "run", side_effect=partial(
                private_run, transport=self.transport(self.cases, wrong=True))), patch("builtins.print"):
            with self.assertRaisesRegex(ValueError, "did not pass"):
                local.diagnose(self.cfg, **self.args, output=output)
        rows = [json.loads(line) for line in output.read_text().splitlines()]
        self.assertEqual(len(rows), 14)
        self.assertFalse(rows[-1]["diagnostic_gate_pass"])
        self.assertFalse(rows[-1]["production_authorized"])
