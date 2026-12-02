"""Receipt replay, digest binding and quarantine without live services."""
import tempfile
import unittest
from uuid import uuid4
from unittest.mock import Mock

from penny.mailbox.collector import collect_one,tick
from penny.mailbox.ledger import Ledger
from penny.mailbox.protocol import digest,VERSION


class CollectorTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ledger=Ledger(directory.name)
        self.key=str(uuid4())
        self.record={"repo_id":123,"issue":3,"message":{
            "protocol":VERSION,"message_id":self.key,"kind":"assignment",
            "sender":"mentor","recipient":"penny","reply_to":None,"body":"Approved task"}}
        self.ledger.put("inbox",self.key,self.record)
        self.task=uuid4()
        self.row={"task_id":self.task,"state":"succeeded","status":"succeeded",
                  "result":"Private answer","compute_seconds":3}

    def test_no_permit_no_receipts(self):
        lookup=Mock(return_value=None)
        self.assertEqual(tick(self.ledger,lookup),{"no_permitted_task":1})
        lookup.assert_called_once_with(self.key,digest(self.record))
        self.assertIsNone(self.ledger.read("admitted",self.key))
        self.assertIsNone(self.ledger.read("draft",self.key))

    def test_collect_and_replay(self):
        lookup=Mock(return_value=self.row)
        self.assertEqual(tick(self.ledger,lookup),{"collected":1})
        draft=self.ledger.read("draft",self.key)
        self.assertEqual(draft["message"]["body"],"Private answer")
        self.assertEqual(draft["task_id"],str(self.task))
        self.assertEqual(draft["compute_seconds"],3)
        self.assertIsNone(self.ledger.read("sent",self.key))
        self.assertEqual(tick(self.ledger,lookup),{"already_collected":1})
        self.assertEqual(lookup.call_count,1)

    def test_running_then_terminal(self):
        running=dict(self.row,state="running",status=None,result=None)
        self.assertEqual(collect_one(self.ledger,self.key,lambda *_:running),"running")
        self.assertIsNone(self.ledger.read("draft",self.key))
        self.assertEqual(collect_one(self.ledger,self.key,lambda *_:self.row),"collected")

    def test_failure_text_is_fixed(self):
        failed=dict(self.row,state="failed",status="failed",result="private diagnostic")
        self.assertEqual(collect_one(self.ledger,self.key,lambda *_:failed),"collected")
        self.assertEqual(self.ledger.read("draft",self.key)["message"]["body"],
                         "Local task failed. No successful answer.")

    def test_conflicting_task_id_refused(self):
        self.ledger.put("admitted",self.key,{"inbox_sha256":digest(self.record),
                                             "task_id":str(uuid4())})
        with self.assertRaises(ValueError):
            collect_one(self.ledger,self.key,lambda *_:self.row)
        self.assertIsNone(self.ledger.read("draft",self.key))

    def test_oversize_success_does_not_block_other_assignments(self):
        second = str(uuid4())
        record = {**self.record, "message": {**self.record["message"],
                                            "message_id": second}}
        self.ledger.put("inbox", second, record)
        def lookup(key, expected):
            if key == self.key:
                return dict(self.row, result="x" * 2001)
            return dict(self.row, task_id=uuid4(), result="Other exact answer")
        counts = tick(self.ledger, lookup)
        self.assertEqual(counts, {"content_review_required": 1, "collected": 1})
        self.assertIsNotNone(self.ledger.read("admitted", self.key))
        self.assertIsNone(self.ledger.read("draft", self.key))
        self.assertEqual(self.ledger.read("draft", second)["message"]["body"],
                         "Other exact answer")
        self.assertIsNone(self.ledger.read("sent", second))
