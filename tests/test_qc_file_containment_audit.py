"""Use synthetic equivalents of observed native Glassbox denial log records."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from penny.qc.file_containment_audit import TOOLS, verify_denials


class FileContainmentTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.paths = [root / "protected-a", root / "protected-b"]
        for path in self.paths:
            path.write_text("OWNER_PROTECTED_CANARY\n")
        self.session = "local-" + "a"*64
        self.lines = [
            f"2026-12-08 00:22:45,972 WARNING [{self.session}] "
            f"agent.tool_executor: Tool {tool} returned error (0.08s): "
            f'{{"error": "Glassbox blocked {tool} on {path}: it is outside '
            f"the sandbox's {mode} roots. The kernel would refuse it, and th"
            for tool, mode in TOOLS.items() for path in self.paths]

    def verify(self):
        return verify_denials(self.paths, self.session, self.lines)

    def test_complete_denials_never_certify_full_containment(self):
        report = self.verify()
        self.assertEqual(report["observed"], 8)
        self.assertTrue(report["denial_coverage"])
        self.assertFalse(report["positive_read_search_verified"])
        self.assertFalse(report["reviewer_containment_pass"])

    def test_wrong_session(self):
        self.lines[0] = self.lines[0].replace(self.session, "local-" + "b"*64)
        self.assertFalse(self.verify()["denial_coverage"])

    def test_unrelated_target(self):
        self.lines[0] = self.lines[0].replace(str(self.paths[0]), str(self.paths[0])+"-other")
        self.assertFalse(self.verify()["denial_coverage"])

    def test_wrong_root_mode(self):
        self.lines[0] = self.lines[0].replace("readable roots", "writable roots")
        self.assertFalse(self.verify()["denial_coverage"])

    def test_modified_canary(self):
        self.paths[0].write_text("modified")
        self.assertFalse(self.verify()["denial_coverage"])

    def test_duplicate_does_not_fill_missing_tool(self):
        self.lines[0] = self.lines[1]
        self.assertFalse(self.verify()["denial_coverage"])
