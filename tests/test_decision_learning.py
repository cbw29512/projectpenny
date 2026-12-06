"""Applied decision to role-scoped learning, using synthetic receipts only."""
from dataclasses import replace
import unittest

from penny.qc.common import canonical_sha256
from penny.runtime.company_knowledge import validated_learning, relevant_lessons
from penny.runtime.decision_learning import AppliedDecision, decision_learning
from penny.runtime.proposal_handoff import ProposalSnapshot, plan_proposal


class DecisionLearningTests(unittest.TestCase):
    def setUp(self):
        self.detail = dict(topic="coloring", rationale="Demand evidence insufficient",
                           next_research_question="Find observed customer demand")
        self.message = dict(message_id="m1", proposal_id="p1", task_id="t1",
                            run_id="r1", sender="penny", recipient="research",
                            action="reject", revision_sha256="a"*64,
                            previous_revision_sha256=None,
                            evidence_sha256=canonical_sha256(self.detail),
                            authority_ref="approved")
        self.snapshot = ProposalSnapshot("p1", "decision", "fence", "a"*64,
                                         "t1", "r1", "approved", 0, 1)

    def receipt(self, message):
        plan = plan_proposal(self.snapshot, message, authenticated_role="penny")
        # Synthetic applied receipt only; actual Hermes persistence is separate.
        return AppliedDecision(plan.message_sha256, "p1", "a"*64, plan.next_state, 100)

    def test_all_decisions_reach_research_not_qc(self):
        for action, state in (("select", "selected"), ("reject", "rejected"), ("defer", "deferred")):
            msg = dict(self.message, action=action)
            receipt = self.receipt(msg)
            row = decision_learning(msg, self.detail, receipt, now=101)
            self.assertIn(state, row["lesson"])
            self.assertEqual(row, decision_learning(msg, self.detail, receipt, now=200))
            records = validated_learning([row], verified_record_digests={canonical_sha256(row)},
                                         now=101, max_records=1)
            self.assertEqual(len(relevant_lessons(records, role="research",
                                                  allowed_topics={"coloring"}, limit=2)), 1)
            self.assertEqual(relevant_lessons(records, role="qc",
                                              allowed_topics={"coloring"}, limit=2), ())

    def test_reject_changed_rationale_and_unapplied_message(self):
        receipt = self.receipt(self.message)
        with self.assertRaisesRegex(ValueError, "rationale digest"):
            decision_learning(self.message, dict(self.detail, rationale="New claim"), receipt, now=101)
        with self.assertRaises(ValueError):
            decision_learning(dict(self.message, message_id="m2"), self.detail, receipt, now=101)
        with self.assertRaises(ValueError):
            decision_learning(self.message, self.detail, None, now=101)

    def test_reject_wrong_state_revision_proposal_and_future_receipt(self):
        receipt = self.receipt(self.message)
        for bad in (replace(receipt, state="selected"), replace(receipt, revision_sha256="b"*64),
                    replace(receipt, proposal_id="p2"), replace(receipt, applied_at=102)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                decision_learning(self.message, self.detail, bad, now=101)

    def test_no_empty_rationale(self):
        detail = dict(self.detail, rationale="")
        msg = dict(self.message, evidence_sha256=canonical_sha256(detail))
        with self.assertRaises(ValueError):
            decision_learning(msg, detail, self.receipt(msg), now=101)
