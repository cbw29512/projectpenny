"""Synthetic qualification only; never contacts an agent or Hermes."""
from dataclasses import replace
import unittest

from penny.qc.common import canonical_sha256
from penny.runtime.proposal_handoff import ProposalSnapshot, plan_proposal


class ProposalHandoffTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b, self.ev = "a" * 64, "b" * 64, "e" * 64
        self.s = ProposalSnapshot("proposal-1", "new", "fence-1", None,
                                  "t_1", "run-1", "auth-1", 0, 2)

    def message(self, sender="research", recipient="qc", action="submit",
                revision=None, previous=None):
        return dict(message_id="message-" + self.s.state_token, proposal_id="proposal-1",
                    task_id=self.s.task_id, run_id=self.s.run_id,
                    sender=sender, recipient=recipient, action=action,
                    revision_sha256=revision or self.a,
                    previous_revision_sha256=previous,
                    evidence_sha256=self.ev, authority_ref=self.s.authority_ref)

    def apply_fixture(self, message, role):
        # Simulate a trusted state read/receipt, not a live task transition.
        if role == "qc":
            self.s = replace(self.s, verified_qc_message_sha256=canonical_sha256(message))
        p = plan_proposal(self.s, message, authenticated_role=role)
        self.s = replace(self.s, state=p.next_state,
                         revision_sha256=p.revision_sha256,
                         corrections_used=p.corrections_used,
                         verified_qc_message_sha256=None,
                         state_token=self.s.state_token + "x")
        return p

    def test_proposal_correction_review_and_decision(self):
        self.assertEqual(self.apply_fixture(self.message(), "research").next_state, "review")
        m = self.message("qc", "research", "request_changes")
        self.assertEqual(self.apply_fixture(m, "qc").next_state, "correction")
        m = self.message(action="revise", revision=self.b, previous=self.a)
        self.assertEqual(self.apply_fixture(m, "research").corrections_used, 1)
        m = self.message("qc", "penny", "verify", self.b)
        self.assertEqual(self.apply_fixture(m, "qc").next_state, "decision")
        m = self.message("penny", "research", "select", self.b)
        self.assertEqual(self.apply_fixture(m, "penny").next_state, "selected")

    def test_replay_exact_noop_and_conflicting_replay_rejected(self):
        m = self.message()
        p = self.apply_fixture(m, "research")
        self.s = replace(self.s, applied_message_sha256=p.message_sha256)
        self.assertEqual(plan_proposal(self.s, m, authenticated_role="research").action, "noop")
        with self.assertRaisesRegex(ValueError, "Conflicting replay"):
            plan_proposal(self.s, dict(m, evidence_sha256=self.b), authenticated_role="research")

    def test_historical_replay_preserves_current_revision(self):
        original = self.message()
        receipt = self.apply_fixture(original, "research").message_sha256
        self.apply_fixture(self.message("qc", "research", "request_changes"), "qc")
        self.apply_fixture(self.message(action="revise", revision=self.b, previous=self.a),
                           "research")
        self.s = replace(self.s, applied_message_sha256=receipt)
        plan = plan_proposal(self.s, original, authenticated_role="research")
        self.assertEqual(plan.action, "noop")
        self.assertEqual(plan.revision_sha256, self.b)
        self.assertEqual(plan.next_state, self.s.state)
        self.assertEqual(plan.corrections_used, 1)
        self.assertEqual(plan.state_token, self.s.state_token)

    def test_receipt_cannot_describe_unsubmitted_proposal(self):
        original = self.message()
        self.s = replace(self.s, applied_message_sha256=canonical_sha256(original))
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            plan_proposal(self.s, original, authenticated_role="research")

    def test_role_run_authority_and_extra_field_rejected(self):
        m = self.message()
        with self.assertRaises(ValueError):
            plan_proposal(self.s, m, authenticated_role="penny")
        for changes in (dict(run_id="old-run"), dict(authority_ref="fake"),
                        dict(proposal_id="other"), dict(extra="untrusted")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan_proposal(self.s, dict(m, **changes), authenticated_role="research")

    def test_no_self_approval_or_ceo_bypass(self):
        self.apply_fixture(self.message(), "research")
        for sender, recipient, action in (("research", "penny", "verify"),
                                          ("penny", "research", "select")):
            with self.assertRaises(ValueError):
                plan_proposal(self.s, self.message(sender, recipient, action),
                              authenticated_role=sender)

    def test_qc_receipt_must_bind_exact_message(self):
        self.apply_fixture(self.message(), "research")
        m = self.message("qc", "penny", "verify")
        with self.assertRaisesRegex(ValueError, "receipt"):
            plan_proposal(self.s, m, authenticated_role="qc")
        self.s = replace(self.s, verified_qc_message_sha256=canonical_sha256(m))
        with self.assertRaisesRegex(ValueError, "receipt"):
            plan_proposal(self.s, dict(m, evidence_sha256=self.b), authenticated_role="qc")

    def test_stale_and_unchanged_revision_rejected(self):
        self.apply_fixture(self.message(), "research")
        self.apply_fixture(self.message("qc", "research", "request_changes"), "qc")
        for revision, previous in ((self.a, self.a), (self.b, self.b)):
            with self.assertRaisesRegex(ValueError, "correction"):
                plan_proposal(self.s, self.message(action="revise", revision=revision,
                              previous=previous), authenticated_role="research")
        self.apply_fixture(self.message(action="revise", revision=self.b, previous=self.a),
                           "research")
        m = self.message("qc", "penny", "verify", self.a)
        self.s = replace(self.s, verified_qc_message_sha256=canonical_sha256(m))
        with self.assertRaisesRegex(ValueError, "revision"):
            plan_proposal(self.s, m, authenticated_role="qc")

    def test_exhausted_budget_does_not_create_another_task(self):
        self.apply_fixture(self.message(), "research")
        self.s = replace(self.s, corrections_used=2)
        m = self.message("qc", "research", "request_changes")
        self.s = replace(self.s, verified_qc_message_sha256=canonical_sha256(m))
        with self.assertRaisesRegex(ValueError, "exhausted"):
            plan_proposal(self.s, m, authenticated_role="qc")

    def test_penny_can_reject_or_defer_verified_proposal(self):
        self.apply_fixture(self.message(), "research")
        self.apply_fixture(self.message("qc", "penny", "verify"), "qc")
        for action, expected in (("reject", "rejected"), ("defer", "deferred")):
            p = plan_proposal(self.s, self.message("penny", "research", action),
                              authenticated_role="penny")
            self.assertEqual(p.next_state, expected)
