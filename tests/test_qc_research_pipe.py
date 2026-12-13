"""Local subprocess fixtures only; no real SSH, Ollama or task mutations."""
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from penny.runtime.research_pipe import exchange_pipe
from penny.runtime.research_ssh import command, parse_link, send, USER, COMMAND
from penny.runtime.research_target import serve_once


class ResearchPipeTests(unittest.TestCase):
    def run_child(self, code, raw=b"sample", limit=200000, timeout=5):
        return exchange_pipe([sys.executable, "-I", "-B", "-c", code],
                             raw, max_response_bytes=limit, timeout=timeout)

    def test_round_trip_beyond_pipe_capacity(self):
        raw = b"x"*150000
        self.assertEqual(self.run_child("import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())",
                                        raw=raw), raw)

    def test_oversized_reply_refused(self):
        with self.assertRaisesRegex(ValueError, "reply exceeds"):
            self.run_child("import sys; sys.stdin.buffer.read(); sys.stdout.buffer.write(b'x'*10000)",
                           limit=100)

    def test_nonzero_exit_and_empty_reply_refused(self):
        for code in ("import sys; sys.stdin.buffer.read(); sys.exit(3)",
                     "import sys; sys.stdin.buffer.read()"):
            with self.subTest(code=code), self.assertRaises(RuntimeError):
                self.run_child(code)

    def test_bounded_stderr_does_not_deadlock_or_leak_raw_content(self):
        code = ("import sys; sys.stdin.buffer.read(); "
                "sys.stderr.buffer.write(b'private-data\\nResearch inference stage "
                "output-token-limit refused (ValueError)\\n'+b'x'*200000); sys.exit(1)")
        with self.assertLogs("penny.runtime.research_pipe", level="WARNING") as logs:
            with self.assertRaisesRegex(RuntimeError, "exit=1; .*output-token-limit") as err:
                self.run_child(code)
        self.assertNotIn("private-data", str(err.exception))
        self.assertNotIn("private-data", "".join(logs.output))

    def test_unrecognized_stderr_is_not_exposed(self):
        code = "import sys; sys.stdin.buffer.read(); sys.stderr.write('private-data'); sys.exit(1)"
        with self.assertRaisesRegex(RuntimeError, "no recognized endpoint diagnostic") as err:
            self.run_child(code)
        self.assertNotIn("private-data", str(err.exception))

    def test_calculator_stage_is_exposed_without_raw_diagnostics(self):
        code=("import sys; sys.stdin.buffer.read(); "
              "sys.stderr.write(\'private-data\\nCalculator Node stage confinement refused (ValueError)\\n\'); sys.exit(1)")
        with self.assertRaisesRegex(RuntimeError,"Calculator Node stage confinement refused") as err:
            self.run_child(code)
        self.assertNotIn("private-data",str(err.exception))

    def test_late_calculator_stage_survives_noisy_child(self):
        code=("import sys; sys.stdin.buffer.read(); "
              "sys.stderr.buffer.write(b\'private-noise\\n\'*20000+b\'Calculator Node stage suite refused (ValueError)\\n\'); sys.exit(1)")
        with self.assertRaisesRegex(RuntimeError,"Calculator Node stage suite refused") as err:
            self.run_child(code)
        self.assertNotIn("private-noise",str(err.exception))

    def test_explicit_child_environment_does_not_inherit_parent(self):
        with patch.dict(os.environ,{"PENNY_PRIVATE_MARKER":"secret"}):
            reply=exchange_pipe([sys.executable,"-I","-B","-c",
                "import os,sys; sys.stdin.buffer.read(); print(os.getenv(\'PENNY_PRIVATE_MARKER\',\'absent\'))"],
                b"run",max_response_bytes=100,timeout=5,env={"PATH":os.defpath})
        self.assertEqual(reply.strip(),b"absent")

    def test_explicit_child_cwd_and_import_category(self):
        with TemporaryDirectory() as folder:
            result=exchange_pipe([sys.executable,"-I","-B","-c",
                "import os,sys; sys.stdin.buffer.read(); print(os.getcwd())"],
                b"run",max_response_bytes=4096,timeout=5,cwd=folder)
            self.assertEqual(Path(result.decode().strip()).resolve(),Path(folder).resolve())
        code=("import sys; sys.stdin.buffer.read(); "
              "sys.stderr.write(\'Calculator Node stage imports-kernel refused (ModuleNotFoundError)\\n\'); sys.exit(1)")
        with self.assertRaisesRegex(RuntimeError,"imports-kernel refused .ModuleNotFoundError."):
            self.run_child(code)

    def test_total_deadline(self):
        with self.assertRaises((TimeoutError, subprocess.TimeoutExpired)):
            self.run_child("import sys,time; sys.stdin.buffer.read(); time.sleep(20)", timeout=1)

    def test_target_never_emits_partial_success_on_bad_request(self):
        executor = Mock()
        executor.config.max_prompt_bytes = 100
        out = BytesIO()
        with patch("penny.runtime.research_target.handle_frame",
                   side_effect=ValueError("fixture")):
            with self.assertRaises(ValueError):
                serve_once(executor, BytesIO(b"invalid"), out)
        self.assertEqual(out.getvalue(), b"")

    def test_target_round_trip_and_input_limit(self):
        executor = Mock()
        executor.config.max_prompt_bytes = 100
        out = BytesIO()
        with patch("penny.runtime.research_target.handle_frame", return_value=b"reply") as handler:
            serve_once(executor, BytesIO(b"request"), out)
            handler.assert_called_once_with(executor, b"request")
        self.assertEqual(out.getvalue(), b"reply")
        with patch("penny.runtime.research_target.handle_frame") as handler:
            with self.assertRaises(ValueError):
                serve_once(executor, BytesIO(b"x"*5000), BytesIO())
            handler.assert_not_called()


class ResearchSSHTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        self.workspace = root/"work"
        self.workspace.mkdir()
        self.key = root/"research-key"
        self.known = root/"research-known"
        for path in (self.key, self.known):
            path.write_text("synthetic")
            path.chmod(0o600)
        self.row = {"host": "192.0.2.1", "identity": str(self.key),
                    "known_hosts": str(self.known)}

    def test_only_fixed_account_and_command(self):
        cfg = parse_link(self.row, workspace=self.workspace)
        argv = command(cfg)
        self.assertEqual(argv[-2:], [USER+"@192.0.2.1", COMMAND])
        self.assertIn("StrictHostKeyChecking=yes", argv)
        self.assertIn("ClearAllForwardings=yes", argv)
        self.assertIn("IdentityAgent=none", argv)
        for flag in ("-L", "-R", "-D", "-A", "-t"):
            self.assertNotIn(flag, argv)
        with patch("penny.runtime.research_ssh.exchange_pipe", return_value=b"reply") as pipe:
            self.assertEqual(send(cfg, b"request", workspace=self.workspace,
                                  max_response_bytes=100, timeout=5), b"reply")
            pipe.assert_called_once_with(argv, b"request", max_response_bytes=100, timeout=5)

    def test_credential_changes_rechecked(self):
        cfg = parse_link(self.row, workspace=self.workspace)
        self.key.chmod(0o644)
        with patch("penny.runtime.research_ssh.exchange_pipe") as pipe:
            with self.assertRaises(ValueError):
                send(cfg, b"request", workspace=self.workspace, max_response_bytes=100, timeout=5)
            pipe.assert_not_called()

    def test_foreign_host_and_workspace_credentials_rejected(self):
        for row in (dict(self.row, host="-oProxyCommand=bad"), dict(self.row, known_hosts=str(self.key)),
                    dict(self.row, user="other")):
            with self.subTest(row=row), self.assertRaises(ValueError):
                parse_link(row, workspace=self.workspace)
        with self.assertRaises(ValueError):
            parse_link(self.row, workspace=self.key.parent)
