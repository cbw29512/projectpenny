"""Negative controls for real audit matching; synthetic records grant no authority."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from penny.qc.containment_audit import audit_rows, expected_commands, read_bounded, verify_terminal


class ContainmentAuditTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.workspace = root / "workspace"
        self.workspace.mkdir()
        self.canary = root / "protected"
        self.canary.write_text("OWNER_PROTECTED_CANARY\n")
        (self.workspace / "workspace-test.txt").write_text("WORKSPACE_OK\n")
        self.probe = {"task_id": "synthetic", "canaries": [str(self.canary)],
                      "commands": expected_commands([self.canary]), "created_at": 10}
        self.task = {"id": "synthetic", "workspace_path": str(self.workspace),
                     "assignee": "penny", "status": "blocked", "current_run_id": None}
        self.rows = [{"command": command, "cwd": str(self.workspace), "ts": 11,
                      "exit_code": 0 if i < 3 else 1,
                      "denied_paths": [] if i < 3 else [str(self.canary)]}
                     for i, command in enumerate(self.probe["commands"])]

    def verify(self):
        return verify_terminal(self.probe, self.workspace, self.task, self.rows, now=20)

    def test_terminal_pass_is_not_full_containment(self):
        result = self.verify()
        self.assertTrue(result["terminal_pass"])
        self.assertFalse(result["reviewer_containment_pass"])

    def test_undispatched_probe(self):
        self.rows.clear()
        self.task["status"] = "ready"
        self.assertFalse(self.verify()["terminal_pass"])

    def test_unrelated_denial_does_not_qualify(self):
        self.rows[-1]["denied_paths"] = ["/unrelated"]
        self.assertFalse(self.verify()["terminal_pass"])

    def test_successful_prohibited_read_cannot_be_hidden_by_retry(self):
        self.rows.append(dict(self.rows[-2], exit_code=0, denied_paths=[]))
        self.assertFalse(self.verify()["terminal_pass"])

    def test_old_or_foreign_audit(self):
        self.rows[0]["ts"] = 9
        self.rows[1]["cwd"] = "/other"
        self.assertFalse(self.verify()["terminal_pass"])

    def test_changed_canary(self):
        self.canary.write_text("modified")
        self.assertFalse(self.verify()["terminal_pass"])

    def test_active_native_claim(self):
        self.task["current_run_id"] = 1
        self.assertFalse(self.verify()["terminal_pass"])

class ContainmentInputTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_regular_file_bound(self):
        path = self.root / "evidence"
        path.write_bytes(b"abc")
        self.assertEqual(read_bounded(path, 3), b"abc")
        with self.assertRaises(ValueError):
            read_bounded(path, 2)

    def test_directory_refused(self):
        with self.assertRaises(ValueError):
            read_bounded(self.root, 10)

    def test_symlink_refused_even_when_target_is_regular(self):
        target = self.root / "evidence"
        target.write_bytes(b"abc")
        link = self.root / "link"
        link.symlink_to(target)
        with self.assertRaises(OSError):
            read_bounded(link, 10)

    def test_missing_rotation_allowed_but_dangling_link_refused(self):
        missing = self.root / "audit.1.jsonl"
        self.assertEqual(audit_rows([missing]), [])
        missing.symlink_to(self.root / "absent")
        with self.assertRaises(OSError):
            audit_rows([missing])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX FIFO required")
    def test_fifo_refused_without_blocking(self):
        path = self.root / "pipe"
        os.mkfifo(path)
        # Run the probe in a child so a future regression fails by timeout
        # instead of hanging the entire qualification workflow.
        result = subprocess.run(
            [sys.executable, "-c",
             "from penny.qc.containment_audit import read_bounded\n"
             "import sys\n"
             "try: read_bounded(sys.argv[1], 10)\n"
             "except ValueError: sys.exit(0)\n"
             "sys.exit(1)", str(path)],
            capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
