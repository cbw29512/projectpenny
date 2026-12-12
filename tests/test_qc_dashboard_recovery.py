"""Exercise recovery policy without restarting real services."""
from pathlib import Path
from tempfile import TemporaryDirectory
import errno
import subprocess
import unittest
from unittest.mock import patch

from scripts import dashboard_recovery as recovery


class DashboardRecoveryTests(unittest.TestCase):
    def test_two_failures_cooldown_and_health(self):
        state = {"failures": 0, "last_attempt": 0}
        state, attempt = recovery.decide(state, "failed", 1000)
        self.assertFalse(attempt)
        state, attempt = recovery.decide(state, "failed", 1030)
        self.assertTrue(attempt)
        for now in (1060, 1090, 1329):
            state, attempt = recovery.decide(state, "failed", now)
            self.assertFalse(attempt)
        state, attempt = recovery.decide(state, "failed", 1330)
        self.assertTrue(attempt)
        state, attempt = recovery.decide(state, "healthy", 1360)
        self.assertEqual(state["failures"], 0)
        self.assertFalse(attempt)

    def test_unknown_and_inactive_break_consecutive_failures(self):
        for observed in ("inactive", "unknown", "healthy"):
            state, attempt = recovery.decide(
                {"failures": 1, "last_attempt": 0}, observed, 1000)
            self.assertEqual(state["failures"], 0)
            self.assertFalse(attempt)

    @patch.object(recovery.subprocess, "run")
    @patch.object(recovery.http.client, "HTTPConnection")
    def test_probe(self, connect, run):
        run.return_value = subprocess.CompletedProcess([], 0, "active\n")
        conn = connect.return_value
        for code, expected in ((200, "healthy"), (500, "failed"), (404, "unknown")):
            conn.getresponse.return_value.status = code
            self.assertEqual(recovery.observe(), expected)
        conn.request.side_effect = ConnectionRefusedError(errno.ECONNREFUSED, "refused")
        self.assertEqual(recovery.observe(), "failed")
        conn.request.side_effect = TimeoutError("slow")
        self.assertEqual(recovery.observe(), "unknown")
        self.assertEqual(conn.close.call_count, 5)
        run.return_value = subprocess.CompletedProcess([], 3, "inactive\n")
        self.assertEqual(recovery.observe(), "inactive")
        self.assertEqual(conn.close.call_count, 5)

    @patch.object(recovery.http.client, "HTTPConnection")
    @patch.object(recovery.subprocess, "run")
    def test_unavailable_service_query_is_inconclusive(self, run, connect):
        for exc in (subprocess.TimeoutExpired("systemctl", 2),
                    FileNotFoundError("systemctl")):
            run.side_effect = exc
            self.assertEqual(recovery.observe(), "unknown")
        run.side_effect = None
        run.return_value = subprocess.CompletedProcess([], 1, "")
        self.assertEqual(recovery.observe(), "unknown")
        connect.assert_not_called()

    @patch.object(recovery.http.client, "HTTPConnection")
    @patch.object(recovery.subprocess, "run")
    def test_service_query_timeout_breaks_failure_sequence(self, run, connect):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            recovery.persist(path, {"failures": 1, "last_attempt": 0})
            run.side_effect = subprocess.TimeoutExpired("systemctl", 2)
            state = recovery.cycle(path)
            self.assertEqual(state["observed"], "unknown")
            self.assertEqual(state["failures"], 0)
            self.assertEqual(recovery.read_state(path), state)
            run.side_effect = None
            run.return_value = subprocess.CompletedProcess([], 0, "active\n")
            connect.return_value.getresponse.return_value.status = 500
            self.assertEqual(recovery.cycle(path)["failures"], 1)
            self.assertEqual(run.call_count, 2)

    @patch.object(recovery.subprocess, "run")
    @patch.object(recovery, "observe", return_value="failed")
    def test_persist_before_bounded_restart(self, observe, run):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            recovery.cycle(path)
            run.assert_not_called()
            def check_persist(*args, **kwargs):
                self.assertGreater(recovery.read_state(path)["last_attempt"], 0)
                self.assertEqual(args[0], ["systemctl", "--user", "--no-block",
                                          "try-restart", recovery.UNIT])
                raise subprocess.CalledProcessError(1, args[0])
            run.side_effect = check_persist
            with self.assertRaises(subprocess.CalledProcessError):
                recovery.cycle(path)
            recovery.cycle(path)
            recovery.cycle(path)
            self.assertEqual(run.call_count, 1)

    @patch.object(recovery.subprocess, "run")
    def test_corrupt_state_fails_closed(self, run):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            path.write_text('{"failures": 99, "last_attempt": 0}')
            with self.assertRaises(ValueError):
                recovery.cycle(path)
            run.assert_not_called()
