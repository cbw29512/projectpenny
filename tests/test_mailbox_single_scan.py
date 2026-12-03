"""Single verified scan shared by inbox intake and existing screen projection."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from penny.mailbox.__main__ import main
from penny.mailbox.github import GitHub
from penny.mailbox.ledger import Ledger
from penny.mailbox.protocol import VERSION, wire


class SingleScanTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.receipts = self.root / "receipts"
        self.ledger = Ledger(self.receipts)
        self.output = self.root / "screen.json"
        self.message = {"protocol": VERSION, "message_id": str(uuid4()),
                        "kind": "assignment", "sender": "mentor", "recipient": "penny",
                        "reply_to": None, "body": "Review a concept."}
        self.client = GitHub.__new__(GitHub)
        self.client.config = {"repo_id": 1, "issue": 3, "actor_id": 2}
        self.client.verify = Mock(return_value={"id": 4, "user": {"id": 2},
                                                "body": wire(self.message),
                                                "created_at": "2026-12-02T13:00:00Z"})
        self.client.comments = Mock(return_value=[])
        self.client._request = Mock(side_effect=AssertionError("unexpected transport"))

    def run_poll(self):
        with patch("penny.mailbox.github.GitHub", return_value=self.client):
            return main(["--root", str(self.receipts), "poll",
                         "--display-output", str(self.output)])

    def test_one_scan_writes_inbox_then_projection(self):
        self.assertEqual(self.run_poll(), 0)
        self.client.verify.assert_called_once()
        self.client.comments.assert_called_once()
        self.client._request.assert_not_called()
        self.assertEqual(self.ledger.read("inbox", self.message["message_id"])["message"],
                         self.message)
        state = json.loads(self.output.read_text())
        self.assertEqual(state["rows"][0]["text"], self.message["body"])
        self.assertEqual(state["rows"][0]["phase"], "awaiting_approval")
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o640)

    def test_incomplete_scan_preserves_previous_projection(self):
        self.output.write_text("previous projection")
        self.client.comments.side_effect = RuntimeError("incomplete scan")
        self.assertEqual(self.run_poll(), 1)
        self.assertEqual(self.output.read_text(), "previous projection")
        self.assertIsNone(self.ledger.read("inbox", self.message["message_id"]))

    def test_conflicting_inbox_preserves_previous_projection(self):
        self.ledger.put("inbox", self.message["message_id"], {"conflict": True})
        self.output.write_text("previous projection")
        self.assertEqual(self.run_poll(), 1)
        self.assertEqual(self.output.read_text(), "previous projection")
        self.assertEqual(self.ledger.read("inbox", self.message["message_id"]),
                         {"conflict": True})
