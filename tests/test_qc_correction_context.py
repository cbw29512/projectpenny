"""Exercise receipt-backed feedback delivered to Penny's active correction turn."""
import unittest
from types import SimpleNamespace as Row
from unittest.mock import Mock

from penny.qc.correction_context import current_correction_context


class CorrectionContextTests(unittest.TestCase):
    def setUp(self):
        self.policy=Row(review=Row(reviewer_profile="qc"),
                        limits=Row(max_payload_bytes=8192))
        self.context={"task_id":"calculator","run_id":9}
        self.current=Row(started_at=40)
        self.kernel=Mock()
        self.kernel.list_events.return_value=[
            Row(kind="changes_requested",id=3,run_id=4),
            Row(kind="changes_requested",id=6,run_id=7),
            Row(kind="claimed",id=8,run_id=9)]
        self.kernel.list_runs.return_value=[
            Row(id=7,profile="qc",outcome="changes_requested",ended_at=35)]
        self.verify=Mock(return_value=({"verdict":"fail","revision":"a"*64,
            "findings":[{"id":"f1","severity":"high","criterion_id":"layout",
                         "artifact":"index.html","location":None,
                         "summary":"Horizontal overflow","evidence_ref":"private-log"}],
            "deterministic_checks":[{"check_id":"browser-responsive-layout","status":"failed"},
                                    {"check_id":"profit-browser-functional","status":"passed"}]},
            "b"*64))

    def read(self):
        return current_correction_context(None,self.policy,self.context,self.current,
                                          verify_result=self.verify,kernel=self.kernel)

    def test_latest_verified_feedback_reaches_producer(self):
        feedback=self.read()
        self.assertIn("Horizontal overflow",feedback)
        self.assertIn("browser-responsive-layout",feedback)
        self.assertNotIn("profit-browser-functional",feedback)
        self.assertNotIn("private-log",feedback)
        self.assertEqual(self.verify.call_args.args[3].run_id,7)
        self.assertEqual(self.verify.call_args.kwargs,
                         {"now":40,"action":"request_changes"})

    def test_initial_turn_needs_no_feedback(self):
        self.kernel.list_events.return_value=[Row(kind="claimed",id=8,run_id=9)]
        self.assertIsNone(self.read())
        self.verify.assert_not_called()

    def test_unverified_receipt_refused(self):
        self.verify.side_effect=ValueError("receipt mismatch")
        with self.assertRaises(ValueError):
            self.read()

    def test_foreign_reviewer_and_future_event_refused(self):
        self.kernel.list_runs.return_value[0].profile="penny"
        with self.assertRaises(ValueError):
            self.read()
        self.kernel.list_runs.return_value[0].profile="qc"
        self.kernel.list_events.return_value.append(Row(kind="changes_requested",id=10,run_id=11))
        with self.assertRaises(ValueError):
            self.read()
        self.verify.assert_not_called()

    def test_oversize_feedback_refused(self):
        self.policy.limits.max_payload_bytes=10
        with self.assertRaises(ValueError):
            self.read()
