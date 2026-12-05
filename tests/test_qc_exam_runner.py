"""Offline orchestration tests for the model examination runner."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from penny.qc.exam_fixtures import cases
from penny.qc.exam_runner import api, run


MODEL = "qwen3:14b"
DIGEST = "a" * 64


class RunnerTests(unittest.TestCase):
    def args(self, output):
        return SimpleNamespace(model=MODEL, allow_model_switch=False, context=8192,
                               suite="smoke", seed=42, think="on", output=str(output))

    def fake_api(self, *, final_digest=DIGEST, prompt_tokens=100, output_tokens=12):
        case_index = {(row.requirement, row.source): row for row in cases()}
        ps_calls = 0

        def call(path, payload=None):
            nonlocal ps_calls
            if path == "/api/tags":
                return {"models": [{"name": MODEL, "digest": DIGEST}]}
            if path == "/api/ps":
                ps_calls += 1
                digest = DIGEST if ps_calls == 1 else final_digest
                return {"models": [{"name": MODEL, "digest": digest,
                                    "context_length": 8192}]}
            if path == "/api/chat":
                data = json.loads(payload["messages"][1]["content"])
                case = case_index[(data["requirement"], data["submission"])]
                response = {"verdict": case.verdict, "evidence": case.evidence,
                            "reason": "Fixture-grounded result"}
                return {"model": MODEL, "done": True, "done_reason": "stop",
                        "prompt_eval_count": prompt_tokens, "eval_count": output_tokens,
                        "message": {"content": json.dumps(response)}}
            raise AssertionError(f"Unexpected API path: {path}")
        return call

    def test_api_rejects_arbitrary_route_without_network(self):
        with patch("urllib.request.build_opener") as opener:
            with self.assertRaisesRegex(ValueError, "Disallowed"):
                api("/api/pull")
            opener.assert_not_called()

    def test_smoke_writes_complete_report_and_does_not_claim_full_gate(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "smoke.jsonl"
            with patch("penny.qc.exam_runner.api", self.fake_api()):
                self.assertEqual(run(self.args(output)), 0)
            rows = [json.loads(line) for line in output.read_text().splitlines()]
            self.assertEqual(rows[0]["event"], "start")
            self.assertEqual(sum(row["event"] == "case" for row in rows), 14)
            self.assertEqual(rows[-1]["event"], "summary")
            self.assertTrue(rows[-1]["gate_pass"])
            self.assertFalse(rows[-1]["full_gate_pass"])

    def test_context_mismatch_stops_before_inference(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "not-created.jsonl"
            call = self.fake_api()
            def wrong_context(path, payload=None):
                row = call(path, payload)
                if path == "/api/ps":
                    row["models"][0]["context_length"] = 16384
                return row
            with patch("penny.qc.exam_runner.api", wrong_context):
                with self.assertRaisesRegex(ValueError, "context differs"):
                    run(self.args(output))
            self.assertFalse(output.exists())

    def test_final_model_digest_change_leaves_partial_report(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "partial.jsonl"
            with patch("penny.qc.exam_runner.api",
                       self.fake_api(final_digest="b" * 64)):
                with self.assertRaisesRegex(ValueError, "Final resident"):
                    run(self.args(output))
            rows = [json.loads(line) for line in output.read_text().splitlines()]
            self.assertEqual(rows[-1]["event"], "case")
            self.assertNotIn("summary", [row["event"] for row in rows])

    def test_context_token_overrun_stops_and_records_no_pass(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "overrun.jsonl"
            with patch("penny.qc.exam_runner.api",
                       self.fake_api(prompt_tokens=8185, output_tokens=12)):
                with self.assertRaisesRegex(ValueError, "token usage"):
                    run(self.args(output))
            rows = [json.loads(line) for line in output.read_text().splitlines()]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["event"], "start")

    def test_existing_report_is_never_overwritten(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "existing.jsonl"
            output.write_text("keep me", encoding="utf-8")
            call = self.fake_api()
            chat_calls = []
            def tracked(path, payload=None):
                if path == "/api/chat":
                    chat_calls.append(path)
                return call(path, payload)
            with patch("penny.qc.exam_runner.api", tracked):
                with self.assertRaises(FileExistsError):
                    run(self.args(output))
            self.assertFalse(chat_calls)
            self.assertEqual(output.read_text(), "keep me")


if __name__ == "__main__":
    unittest.main()
