"""Only the exact initial owner hold is excluded; actual failures remain."""
from types import SimpleNamespace as Row
import unittest

from penny.runtime.proposal_event_history import prior_terminal_events


class ProposalStagingHistoryTests(unittest.TestCase):
    def setUp(self):
        self.events = [
            Row(id=1, run_id=None, kind="created", payload={"status":"blocked"}),
            Row(id=2, run_id=None, kind="blocked", payload={
                "reason":"initial_status","status":"blocked","actor":"owner"}),
            Row(id=3, run_id=None, kind="unblocked", payload={}),
        ]

    def test_initial_hold_is_not_a_terminal_attempt(self):
        self.assertEqual(prior_terminal_events(self.events, 4), [])
        self.assertEqual(prior_terminal_events(self.events, 3), [self.events[1]])

    def test_actual_block_after_admission_remains_terminal(self):
        failure = Row(id=5, run_id=1, kind="blocked", payload={"reason":"failure"})
        self.events += [Row(id=4, run_id=1, kind="claimed"), failure,
                        Row(id=6, run_id=None, kind="unblocked")]
        self.assertEqual(prior_terminal_events(self.events, 7), [failure])

    def test_owner_or_worker_identity_mismatch_is_not_ignored(self):
        for attr, val in (("run_id", 1), ("payload", {"reason":"initial_status"})):
            original = getattr(self.events[1], attr)
            setattr(self.events[1], attr, val)
            self.assertEqual(prior_terminal_events(self.events, 4), [self.events[1]])
            setattr(self.events[1], attr, original)
