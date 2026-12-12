"""Accepted-product delivery reuses existing export/import and bounded transport."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from scripts.deliver_accepted_product import deliver, MAX_BUNDLE
from penny.qc.common import canonical_bytes


class AcceptedDeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.identity = self.root / "identity"
        self.pin = self.root / "known_hosts"
        for path in (self.identity, self.pin):
            path.touch(mode=0o600)
        self.task = "t_195fa06f"
        self.row = {"task_id": self.task}
        self.exchange = Mock(return_value=canonical_bytes(self.row))
        self.target = self.root / "accepted"
        self.importer = Mock(return_value=self.target)

    def run_delivery(self, **overrides):
        args = dict(root=self.root, python="/approved/python",
                    exporter="/approved/export.py", identity=self.identity,
                    known_hosts=self.pin, exchange=self.exchange,
                    importer=self.importer)
        return deliver(self.task, **{**args, **overrides})

    def test_exact_ssh_and_idempotent_readback(self):
        self.assertEqual(self.run_delivery(), self.target)
        args, kwargs = self.exchange.call_args
        self.assertEqual(kwargs, {"max_response_bytes":MAX_BUNDLE,"timeout":60})
        self.assertIn("StrictHostKeyChecking=yes", args[0])
        self.assertEqual(args[0][-2:], ["--task-id", self.task])
        self.assertEqual(self.importer.call_count, 2)
        self.importer.assert_called_with(self.root, self.row, self.task)

    def test_transfer_failure_never_imports(self):
        self.exchange.side_effect = RuntimeError("transport failed")
        with self.assertRaises(RuntimeError):
            self.run_delivery()
        self.importer.assert_not_called()

    def test_wrong_remote_command_never_executes(self):
        with self.assertRaises(ValueError):
            self.run_delivery(exporter="/approved/export.py; id")
        self.exchange.assert_not_called()

    def test_duplicate_response_keys_never_import(self):
        self.exchange.return_value = b'{"task_id":"one","task_id":"two"}'
        with self.assertRaises(ValueError):
            self.run_delivery()
        self.importer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
