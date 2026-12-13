"""Commissioning policy and runtime regression tests; no real authority granted."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock

from penny.qc.browser_commissioning import parse_commissioning, commissioned_runner
from penny.qc.browser_credentials import BrowserReference


class BrowserCommissioningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.ref = BrowserReference("calculator", "a"*64, root)
        key = root / "identity"
        pin = root / "known_hosts"
        key.write_bytes(b"synthetic identity")
        pin.write_bytes(b"synthetic host pin")
        self.cfg = SimpleNamespace(identity=str(key), known_hosts=str(pin))
        self.row = {
            "schema": "penny.browser-commissioning/v1",
            "authority": "owner-approved-physical-and-role-isolation",
            "task_id": self.ref.task_id,
            "credential_sha256": self.ref.credential_sha256,
            "runtime_revision": "b"*40,
            "browser": "Chrome/159.0.8154.58",
            "identity_sha256": sha256(key.read_bytes()).hexdigest(),
            "known_hosts_sha256": sha256(pin.read_bytes()).hexdigest(),
            "diagnostic_sha256": "c"*64,
            "host_isolation_sha256": "d"*64,
            "reviewer_isolation_sha256": "e"*64,
        }

    def test_commissioning_rejects_wrong_scope_and_missing_proofs(self):
        for field, value in (
                ("task_id", "other"), ("credential_sha256", "f"*64),
                ("authority", "model-approved"), ("runtime_revision", "latest"),
                ("reviewer_isolation_sha256", "0"*64),
                ("host_isolation_sha256", "c"*64), ("browser", "anything")):
            row = deepcopy(self.row)
            row[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                parse_commissioning(row, self.ref)
        row = deepcopy(self.row)
        del row["reviewer_isolation_sha256"]
        with self.assertRaises(ValueError):
            parse_commissioning(row, self.ref)

    def test_runner_pins_credentials_before_candidate_exchange(self):
        commission = parse_commissioning(self.row, self.ref)
        reply = {"browser": commission.browser, "runtime_revision": commission.runtime_revision}
        transport = Mock(return_value=reply)
        runner = commissioned_runner(commission, self.cfg, transport)
        self.assertIs(runner(b"html", mode="layout"), reply)
        transport.assert_called_once_with(b"html", mode="layout")
        Path(self.cfg.known_hosts).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            runner(b"html", mode="layout")
        self.assertEqual(transport.call_count, 1)

    def test_browser_version_change_fails_closed(self):
        commission = parse_commissioning(self.row, self.ref)
        runner = commissioned_runner(commission, self.cfg,
            Mock(return_value={"browser": "Chrome/160.0.0.0",
                               "runtime_revision": commission.runtime_revision}))
        with self.assertRaises(ValueError):
            runner(b"html", mode="functional")

    def test_runtime_revision_change_fails_closed(self):
        commission = parse_commissioning(self.row, self.ref)
        runner = commissioned_runner(commission, self.cfg,
            Mock(return_value={"browser": commission.browser,
                               "runtime_revision": "f"*40}))
        with self.assertRaises(ValueError):
            runner(b"html", mode="layout")


if __name__ == "__main__":
    unittest.main()
