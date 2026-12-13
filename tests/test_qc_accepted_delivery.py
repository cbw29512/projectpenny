"""Accepted-product delivery reuses existing export/import and bounded transport."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from scripts.deliver_accepted_product import deliver, MAX_BUNDLE
from penny.qc.common import canonical_bytes,canonical_sha256
from penny.qc.nas_delivery_receipt import from_export,record,delivery_key
from penny.qc.private_record import read_private_record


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


    def accepted_row(self):
        return {"schema":"penny.owner-good-export/v1","task_id":self.task,
                "review_run_id":42,"request_sha256":"a"*64,"receipt_sha256":"b"*64,
                "revision":"c"*64,"files":[{"path":"index.html","sha256":"d"*64,
                                             "size_bytes":12,"base64":"fixture"}]}

    def test_acknowledgement_only_after_exact_nas_readback(self):
        row=self.accepted_row()
        ack=from_export(row)
        reply={"schema":"penny.nas-delivery-recorded/v1","task_id":self.task,
               "delivery_sha256":canonical_sha256(ack)}
        def exchange(cmd,raw,**kwargs):
            if "--record-delivery" in cmd:
                self.assertEqual(self.importer.call_count,2)
                self.assertEqual(raw,canonical_bytes(ack)+b"\\n")
                return canonical_bytes(reply)
            return canonical_bytes(row)
        self.exchange.side_effect=exchange
        self.assertEqual(self.run_delivery(acknowledge=True,if_ready=True),self.target)
        self.assertEqual(self.exchange.call_count,2)
        self.assertNotIn("--if-ready",self.exchange.call_args.args[0])

    def test_failed_readback_never_acknowledges(self):
        self.exchange.return_value=canonical_bytes(self.accepted_row())
        self.importer.side_effect=[self.target,ValueError("Readback differs")]
        with self.assertRaises(ValueError):
            self.run_delivery(acknowledge=True)
        self.exchange.assert_called_once()

    def test_receipt_exact_replay_and_foreign_revision_refusal(self):
        row=self.accepted_row()
        ack=from_export(row)
        archive=self.root/"receipts"
        archive.mkdir(mode=0o700)
        result=record(ack,row,archive)
        self.assertEqual(record(ack,row,archive),result)
        self.assertEqual(read_private_record(archive,delivery_key(ack),max_bytes=4096),
                         canonical_bytes(ack))
        with self.assertRaises(ValueError):
            record({**ack,"revision":"0"*64},row,archive)


if __name__ == "__main__":
    unittest.main()
