import unittest
from penny.qc.state import advance, claim, new_state, reclaim_expired

REVIEW_ID="00000000-0000-4000-8000-000000000001"
REVISION="a"*40


class ReviewStateTests(unittest.TestCase):
    def test_happy_path(self):
        state=new_state(REVIEW_ID, REVISION, now=100)
        state=claim(state, now=100, lease_seconds=30, max_attempts=2)
        for phase in ("fetching", "validating", "reviewing", "pass"):
            state=advance(state, phase, now=101, expected_epoch=state.lease_epoch)
        self.assertEqual(state.phase, "pass")
        self.assertIsNone(state.lease_until)

    def test_expired_lease_fences_old_worker(self):
        state=claim(new_state(REVIEW_ID, REVISION, now=100), now=100,
                    lease_seconds=5, max_attempts=2)
        expired_epoch=state.lease_epoch
        state=reclaim_expired(state, now=105)
        self.assertEqual(state.phase, "eligible")
        self.assertGreater(state.lease_epoch, expired_epoch)
        state=claim(state, now=106, lease_seconds=5, max_attempts=2)
        with self.assertRaisesRegex(ValueError, "Stale"):
            advance(state, "fetching", now=107, expected_epoch=expired_epoch)

    def test_blocked_can_end_any_active_phase(self):
        state=claim(new_state(REVIEW_ID, REVISION, now=100), now=100,
                    lease_seconds=10, max_attempts=1)
        state=advance(state, "blocked", now=101, expected_epoch=state.lease_epoch)
        self.assertEqual(state.phase, "blocked")

    def test_retry_budget_is_bounded(self):
        state=claim(new_state(REVIEW_ID, REVISION, now=100), now=100,
                    lease_seconds=1, max_attempts=1)
        state=reclaim_expired(state, now=101)
        with self.assertRaisesRegex(ValueError, "budget exhausted"):
            claim(state, now=102, lease_seconds=1, max_attempts=1)

    def test_malformed_active_state_without_lease_is_rejected(self):
        state=new_state(REVIEW_ID, REVISION, now=100)
        malformed=type(state)(state.review_id, state.revision, "reviewing", 1, None, 1, 100)
        with self.assertRaisesRegex(ValueError, "requires a fenced lease"):
            reclaim_expired(malformed, now=101)

    def test_terminal_state_cannot_be_reopened(self):
        state=claim(new_state(REVIEW_ID, REVISION, now=100), now=100,
                    lease_seconds=10, max_attempts=1)
        state=advance(state, "blocked", now=101, expected_epoch=state.lease_epoch)
        with self.assertRaises(ValueError):
            advance(state, "reviewing", now=102, expected_epoch=state.lease_epoch)


if __name__ == "__main__":
    unittest.main()
