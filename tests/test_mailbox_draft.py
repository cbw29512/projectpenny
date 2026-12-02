"""Real immutable ledger, synthetic results, no database or remote service."""
import tempfile
import unittest
from uuid import uuid4

from penny.mailbox.draft import build_draft, DraftReviewRequired
from penny.mailbox.ledger import Ledger


class DraftTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ledger = Ledger(directory.name)
        self.key = str(uuid4())
        self.record = {"repo_id": 123, "issue": 3}
        self.admission = {"task_id": str(uuid4())}
        self.row = {"state": "succeeded", "status": "succeeded",
                    "result": "Exact answer", "compute_seconds": 3}

    def build(self, **changes):
        return build_draft(self.ledger, self.key, self.record,
                           self.admission, self.row | changes)

    def test_exact_success_and_replay(self):
        draft = self.build()
        self.assertEqual(draft["message"]["body"], "Exact answer")
        self.assertEqual(self.build(), draft)
        self.assertEqual(self.ledger.read("draft", self.key), draft)

    def test_wire_limit_refuses_without_truncating(self):
        for body in ("x" * 2001, "🪙" * 1000, "", None):
            with self.subTest(body_type=type(body).__name__):
                with self.assertRaises(DraftReviewRequired):
                    self.build(result=body)
                self.assertIsNone(self.ledger.read("draft", self.key))

    def test_failure_diagnostic_stays_private(self):
        draft = self.build(state="failed", status="failed",
                           result="PRIVATE diagnostic")
        self.assertEqual(draft["message"]["body"],
                         "Local task failed. No successful answer.")
        self.assertNotIn("PRIVATE", str(draft))

    def test_inconsistent_evidence_still_refused(self):
        for changes in ({"status": "failed"}, {"compute_seconds": -1},
                        {"compute_seconds": True}, {"state": "unknown"}):
            with self.assertRaises(ValueError) as error:
                self.build(**changes)
            self.assertNotIsInstance(error.exception, DraftReviewRequired)
        self.assertIsNone(self.ledger.read("draft", self.key))

    def test_conflicting_replay_preserves_original(self):
        draft = self.build()
        with self.assertRaises(ValueError):
            self.build(result="Changed answer")
        self.assertEqual(self.ledger.read("draft", self.key), draft)
