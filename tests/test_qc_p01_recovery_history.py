"""Regression tests for the read-only native recovery history guard."""
from types import SimpleNamespace as Row
import unittest
from scripts.p01_owner_release import verify_recovery_history


class RecoveryHistoryTests(unittest.TestCase):
    def setUp(self):
        self.task=Row(status="blocked", assignee="penny", current_run_id=None,
                      claim_lock=None)
        self.runs=[Row(id=18, profile="penny", ended_at=90, outcome="crashed",
                       metadata=None),
                   Row(id=19, profile="penny", ended_at=2000, outcome="timed_out",
                       metadata=None)]
        self.events=[Row(id=495, run_id=19, kind="claimed", payload={}),
                     Row(id=529, run_id=19, kind="timed_out",
                         payload={"limit_seconds":1800, "elapsed_seconds":1805,
                                  "retry_status":"ready"})]

    def check(self):
        verify_recovery_history(self.task,self.runs,self.events,"qc",19)

    def test_observed_timeout(self):
        self.check()

    def test_changed_timeout_refused(self):
        self.events[-1].payload["elapsed_seconds"]=1806
        with self.assertRaises(ValueError):
            self.check()

    def test_new_run_refused(self):
        self.runs.append(Row(id=20, metadata=None))
        with self.assertRaises(ValueError):
            self.check()

    def test_live_claim_refused(self):
        self.task.current_run_id=19
        with self.assertRaises(ValueError):
            self.check()

    def test_independent_handoff_refused(self):
        self.events.append(Row(id=530, run_id=19, kind="review_requested",
                               payload={"implementer":"penny","reviewer":"qc"}))
        with self.assertRaises(ValueError):
            self.check()

    def test_archived_submission_refused(self):
        self.runs[-1].metadata={"penny_review_request_sha256":"a"*64}
        with self.assertRaises(ValueError):
            self.check()
