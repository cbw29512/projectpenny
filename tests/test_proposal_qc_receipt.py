"""Offline authentication regressions for exact QC evidence and handoffs."""
from hashlib import sha256
from types import SimpleNamespace
import unittest

from penny.runtime.proposal_qc_receipt import issue_qc_receipt, verify_qc_receipt


class QCReceiptTests(unittest.TestCase):
    def setUp(self):
        self.lane = SimpleNamespace(board="company", qc_profile="nucbox-qc",
            task_id="existing", proposal_id="p1", authority_ref="approved")
        self.key = b"q"*32  # Synthetic test key only.
        self.evidence = b"independently checked evidence"
        self.message = dict(message_id="m1", proposal_id="p1", task_id="existing",
            run_id="4", sender="qc", recipient="penny", action="verify",
            revision_sha256="a"*64, previous_revision_sha256=None,
            evidence_sha256=sha256(self.evidence).hexdigest(), authority_ref="approved")
        self.receipt = issue_qc_receipt(self.lane,self.message,self.evidence,key=self.key,now=100)

    def verify(self, **changes):
        args = dict(lane=self.lane,message=self.message,evidence=self.evidence,
                    receipt=self.receipt,key=self.key,now=110,max_age=30)
        return verify_qc_receipt(**{**args, **changes})

    def test_exact_receipt(self):
        self.assertEqual(self.verify(), self.receipt["message_sha256"])

    def test_wrong_key(self):
        with self.assertRaisesRegex(ValueError,"authentication"):
            self.verify(key=b"x"*32)

    def test_modified_message_and_evidence(self):
        for change in ({"run_id":"5"},{"revision_sha256":"b"*64},
                       {"action":"request_changes","recipient":"research"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(message={**self.message, **change})
        with self.assertRaisesRegex(ValueError,"evidence"):
            self.verify(evidence=b"tampered")

    def test_wrong_lane(self):
        other = SimpleNamespace(**{**vars(self.lane),"board":"other"})
        with self.assertRaises(ValueError):
            self.verify(lane=other)

    def test_stale_future_and_invalid_policy(self):
        for change in ({"now":131},{"now":99},{"max_age":0},{"max_age":True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(**change)

    def test_receipt_schema_tampering_and_missing_receipt(self):
        for row in (None,{**self.receipt,"issued_at":101},{**self.receipt,"extra":1}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.verify(receipt=row)
