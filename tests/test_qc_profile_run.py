"""Offline profile-session, runner and diagnostic telemetry regression tests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from penny.qc.exam_progress import ExamProgress
from penny.qc.profile_exam import find_case, prompt
from penny.qc.profile_run import run, MODEL
from penny.qc.profile_session import extract, session_from_cli
from penny.qc.semantic_exam_cases import cases

SID = "local-" + "a" * 64


def fixture(case):
    quote = case.artifact.splitlines()[case.line - 1] if case.line else ""
    return json.dumps({"status": case.status, "line": case.line, "quote": quote,
                       "reason": "Synthetic test response"})


class ProfileRunTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.case = find_case("sem-005")
        self.row = {"id": SID, "profile_name": "qc", "model": MODEL,
                    "tool_call_count": 0, "message_count": 2, "system_prompt_hash": "fingerprint",
                    "messages": [
                        {"session_id": SID, "role": "user", "content": prompt(self.case)},
                        {"session_id": SID, "role": "assistant", "content": fixture(self.case),
                         "reasoning": "not the final answer"}]}
        self.report = self.root / "report.jsonl"
        self.calls = 0

    def export(self):
        path = self.root / "session.jsonl"
        path.write_text(json.dumps(self.row) + "\n")
        return path

    def extract(self):
        return extract(self.export(), SID, prompt(self.case), MODEL)

    def test_session_footer_requires_unique_id(self):
        footer = ("Session:   " + SID + "\n").encode()
        self.assertEqual(session_from_cli(footer), SID)
        for raw in (b"no footer", footer + footer):
            with self.assertRaises(ValueError):
                session_from_cli(raw)

    def test_export_uses_final_content_only(self):
        content, meta = self.extract()
        self.assertEqual(content, fixture(self.case))
        self.assertNotIn("reasoning", meta)
        self.assertEqual(meta["session_id"], SID)

    def test_session_mismatch_and_tool_calls_rejected(self):
        for key, bad in (("profile_name", "penny"), ("tool_call_count", 1),
                         ("model", "another-model"), ("id", "wrong")):
            before = self.row[key]
            self.row[key] = bad
            with self.assertRaises(ValueError):
                self.extract()
            self.row[key] = before
        self.row["messages"][0]["content"] = "different prompt"
        with self.assertRaises(ValueError):
            self.extract()

    def test_tool_call_in_message_rejected(self):
        self.row["messages"][1]["tool_calls"] = [{"name": "terminal"}]
        with self.assertRaises(ValueError):
            self.extract()

    def collector(self, message, model, directory, timeout, heartbeat):
        self.calls += 1
        heartbeat()
        checkpoint = json.loads((self.root / "qc-exam-status.json").read_text())
        self.assertEqual(checkpoint["state"], "running")
        self.assertEqual(checkpoint["completed"], self.calls - 1)
        case = next(c for c in cases() if prompt(c) == message)
        self.assertEqual(checkpoint["current_case"], case.case_id)
        return fixture(case), {"session_id": "local-" + format(self.calls, "064x")}

    def run_exam(self, selection, collector=None):
        return run(self.root, self.report, selection, 30,
                   collector=collector or self.collector, identity=lambda _: {"test": 1},
                   residency=lambda: {"model": MODEL})

    def result(self):
        return [json.loads(line) for line in self.report.read_text().splitlines()][-1]

    def test_pilot_never_passes_full_gate(self):
        self.assertEqual(self.run_exam((self.case,)), 0)
        self.assertTrue(self.result()["pilot_pass"])
        self.assertFalse(self.result()["diagnostic_gate_pass"])
        status = json.loads((self.root / "qc-exam-status.json").read_text())
        self.assertEqual((status["state"], status["completed"], status["current_case"]),
                         ("completed", 1, None))

    def test_full_diagnostic_and_checkpoint(self):
        self.assertEqual(self.run_exam(cases()), 0)
        self.assertEqual(self.calls, 24)
        self.assertTrue(self.result()["diagnostic_gate_pass"])
        status = json.loads((self.root / "qc-exam-status.json").read_text())
        self.assertEqual(status["correct"], 24)
        self.assertNotIn("reasoning", status)
        self.assertNotIn("messages", status)

    def test_transport_failure_aborts_without_summary(self):
        def broken(*_):
            raise TimeoutError("test")
        with self.assertRaises(TimeoutError):
            self.run_exam((self.case,), broken)
        self.assertEqual(self.result()["event"], "abort")
        status = json.loads((self.root / "qc-exam-status.json").read_text())
        self.assertEqual(status["state"], "aborted")
        self.assertEqual(status["completed"], 0)

    def test_no_overwrite_existing_report(self):
        self.report.write_text("preserve")
        with self.assertRaises(FileExistsError):
            self.run_exam((self.case,))
        self.assertEqual(self.report.read_text(), "preserve")

    def test_incomplete_checkpoint_cannot_complete(self):
        p = ExamProgress(self.root / "status.json", 24)
        with self.assertRaises(ValueError):
            p.finish("completed")
