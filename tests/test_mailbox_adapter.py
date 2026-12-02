"""Synthetic private receipts and transport checks; no live HTTP or database."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from penny.mailbox.github import GitHub
from penny.mailbox.ledger import Ledger
from penny.mailbox.protocol import VERSION, digest, parse, wire


def message(kind="assignment"):
    return {"protocol":VERSION,"message_id":str(uuid4()),"kind":kind,
            "sender":"mentor","recipient":"penny","reply_to":None,"body":"Test a concept."}


class MailboxTests(unittest.TestCase):
    def test_schema_and_duplicate_json(self):
        value = message()
        self.assertEqual(parse(wire(value)),value)
        with self.assertRaises(ValueError):
            parse(wire(value).replace('"body":','"body":"duplicate","body":'))
        with self.assertRaises(ValueError):
            parse(wire(value)+"\n"+wire(value))
        with self.assertRaises(ValueError):
            wire(dict(value,body="x"*2001))

    def test_immutable_receipt_and_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp))
            value = message()
            key = value["message_id"]
            with ledger.locked():
                ledger.put("inbox",key,value)
                ledger.put("inbox",key,value)
                with self.assertRaises(ValueError):
                    ledger.put("inbox",key,dict(value,body="changed"))
            self.assertEqual(Ledger(Path(tmp)).read("inbox",key),value)

    def client(self):
        client = GitHub.__new__(GitHub)
        client.config = {"repo_id":1,"actor_id":2,"issue":3}
        client.issue = "/issues/3"
        client.verify = Mock()
        client.comments = Mock(return_value=[])
        client._request = Mock()
        return client

    def test_uncertain_post_never_retried_and_reconciles(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp))
            client = self.client()
            key = str(uuid4())
            task = str(uuid4())
            value = dict(message("result"),sender="penny",recipient="mentor",reply_to=key)
            draft = {"repo_id":1,"issue":3,"message":value,"task_id":task,
                     "state":"succeeded","compute_seconds":3}
            body = "Local task: "+task+"; state: succeeded; compute seconds: 3\n\n"+wire(value)
            client._request.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                client.deliver(ledger,key,draft)
            with self.assertRaises(RuntimeError):
                client.deliver(ledger,key,draft)
            self.assertEqual(client._request.call_count,1)
            client.comments.return_value = [{"id":4,"body":body,"user":{"id":2}}]
            self.assertEqual(client.deliver(ledger,key,draft),4)
            self.assertEqual(ledger.read("sent",key)["comment_id"],4)

    def test_poll_actor_and_kind(self):
        client = self.client()
        value = message()
        client.verify.return_value = {"id":10,"body":wire(value),"user":{"id":2}}
        client.comments.return_value = [{"id":11,"body":wire(value),"user":{"id":99}},
            {"id":12,"body":wire(message("feedback")),"user":{"id":2}}]
        result = list(client.poll())
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["source_id"],10)

    def test_wrong_destination_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self.client()
            value = message("result")
            with self.assertRaises(PermissionError):
                client.deliver(Ledger(Path(tmp)),value["message_id"],
                               {"repo_id":9,"issue":3,"message":value})
            client._request.assert_not_called()

    def test_review_digest_changes(self):
        value = message()
        self.assertNotEqual(digest(value),digest(dict(value,body="changed")))

    def test_unreviewed_content_refused(self):
        from penny.mailbox.operator import approved
        value = message()
        with self.assertRaises(PermissionError):
            approved(value,digest(dict(value,body="changed")))
        self.assertEqual(approved(value,digest(value)),value)

    def test_local_queue_preserves_delivery_state(self):
        from penny.mailbox.status import queue
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp))
            value = message()
            key = value["message_id"]
            inbox = {"message":value}
            ledger.put("inbox",key,inbox)
            self.assertEqual(list(queue(ledger))[0]["phase"],"awaiting_approval")
            task = str(uuid4())
            ledger.put("admitted",key,{"inbox_sha256":digest(inbox),"task_id":task})
            self.assertEqual(list(queue(ledger))[0]["phase"],"admitted")
            draft = {"task_id":task}
            ledger.put("draft",key,draft)
            self.assertEqual(list(queue(ledger))[0]["phase"],"awaiting_delivery_review")
            ledger.put("pending",key,draft)
            self.assertEqual(list(queue(ledger))[0]["phase"],"delivery_uncertain")
            ledger.put("sent",key,{"draft":draft,"comment_id":12})
            self.assertEqual(list(queue(ledger))[0]["phase"],"sent")
