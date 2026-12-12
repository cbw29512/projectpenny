"""Test the fixed browser command without accessing a host or starting Chromium."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ROOT / "deployment/browser/run-browser"


class BrowserCommandTests(unittest.TestCase):
    def invoke(self, script, value):
        env = dict(os.environ)
        env.pop("SSH_ORIGINAL_COMMAND", None)
        if value is not None:
            env["SSH_ORIGINAL_COMMAND"] = value
        return subprocess.run(["/bin/sh", str(script)], env=env,
            input=b"untrusted request", capture_output=True, timeout=5)

    def test_reject_unapproved_command(self):
        for value in (None, "", "sh", "penny-browser-exchange-v1; id"):
            with self.subTest(command=value):
                result = self.invoke(COMMAND, value)
                self.assertEqual(result.returncode, 126)
                self.assertIn(b"Browser command not permitted", result.stderr)

    def test_missing_launcher_refuses_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "command"
            # Only substitute a nonexistent test path; no production access.
            launcher = Path(folder) / "missing"
            script.write_text(COMMAND.read_text().replace(
                "/opt/penny-browser-link/isolated-browser", str(launcher)))
            result = self.invoke(script, "penny-browser-exchange-v1")
            self.assertEqual(result.returncode, 126)
            self.assertIn(b"Browser isolation launcher not provisioned", result.stderr)

    def test_fixed_launcher_preserves_request(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "command"
            launcher = Path(folder) / "launcher"
            launcher.write_text("#!/bin/sh\nexec /bin/cat\n")
            launcher.chmod(0o700)
            script.write_text(COMMAND.read_text().replace(
                "/opt/penny-browser-link/isolated-browser", str(launcher)))
            result = self.invoke(script, "penny-browser-exchange-v1")
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"untrusted request")
