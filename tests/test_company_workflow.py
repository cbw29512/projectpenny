"""Synthetic archive and recovery qualification; no live services."""
from dataclasses import replace
import unittest

from penny.qc.common import canonical_sha256
from penny.runtime.company_knowledge import validated_learning, relevant_lessons
from penny.runtime.company_recovery import RecoverySnapshot, RecoveryEvidence, plan_recovery


class KnowledgeTests(unittest.TestCase):
    def row(self, rid="1", **changes):
        return dict(dict(record_id=rid, task_id="t_1", run_id="r_1",
                         actor="qc", kind="review_defect", recorded_at=100,
                         revision_sha256="a"*64, evidence_sha256="b"*64,
                         topic="test", lesson="Check exact source", supersedes=None),
                    **changes)

    def validate(self, rows):
        return validated_learning(rows, verified_record_digests={canonical_sha256(r) for r in rows},
                                  now=200, max_records=10)

    def test_shared_technical_lesson_but_business_outcome_isolated(self):
        rows = self.validate([self.row(), self.row("2", actor="penny",
                             kind="commercial_outcome")])
        for role in ("research", "penny"):
            self.assertEqual(len(relevant_lessons(rows, role=role,
                                                 allowed_topics={"test"}, limit=10)), 2)
        qc = relevant_lessons(rows, role="qc", allowed_topics={"test"}, limit=10)
        self.assertEqual([r.record_id for r in qc], ["1"])
        self.assertEqual(relevant_lessons(rows, role="penny", allowed_topics=set(), limit=10), ())

    def test_exact_receipt_required(self):
        row = self.row()
        with self.assertRaisesRegex(ValueError, "receipt"):
            validated_learning([dict(row, lesson="Changed")],
                               verified_record_digests={canonical_sha256(row)}, now=200, max_records=10)

    def test_correction_preserves_history_and_replaces_active_lesson(self):
        rows = self.validate([self.row(), self.row("2", supersedes="1", lesson="Corrected")])
        self.assertEqual([r.record_id for r in rows], ["2"])

    def test_invalid_lineage_and_origin_rejected(self):
        for rows in ([self.row(), self.row("2", supersedes="missing")],
                     [self.row(), self.row("2", supersedes="1", topic="other")],
                     [self.row(), self.row("2", supersedes="1"), self.row("3", supersedes="1")],
                     [self.row(actor="research", kind="commercial_outcome")],
                     [self.row(actor="penny")],
                     [self.row(recorded_at=201)],
                     [self.row(), self.row()]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.validate(rows)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.s = RecoverySnapshot("t_1", "r_1", "fence", "research", "running",
                                  "a"*64, 0, 2, None)
        self.e = RecoveryEvidence("a"*64, "b"*64, "c"*64, "approved-diagnostic", None, None)

    def plan(self, s=None, e=None, role="research"):
        return plan_recovery(s or self.s, e or self.e, authenticated_role=role)

    def test_authorized_repair_first(self):
        self.assertEqual(self.plan().action, "prepare_repair")
        e = replace(self.e, dependency_kind="owner_input", owner_action="Supply approved key")
        self.assertEqual(self.plan(e=e).action, "prepare_repair")

    def test_unchanged_retry_and_exhaustion_do_not_repeat(self):
        for s in (replace(self.s, attempts_used=1, last_attempt_condition_sha256="b"*64),
                  replace(self.s, attempts_used=2, last_attempt_condition_sha256="d"*64)):
            self.assertEqual(self.plan(s=s).action, "internal_dependency")

    def test_changed_condition_allows_bounded_repair(self):
        s = replace(self.s, attempts_used=1, last_attempt_condition_sha256="d"*64)
        self.assertEqual(self.plan(s=s).action, "prepare_repair")

    def test_owner_escalation_requires_real_blocked_state(self):
        e = replace(self.e, safe_repair_ref=None, dependency_kind="authorization",
                    owner_action="Approve exact source access")
        self.assertEqual(self.plan(e=e).action, "prepare_block")
        self.assertEqual(self.plan(s=replace(self.s, state="blocked"), e=e).action, "owner_dependency")

    def test_defect_goes_to_department_not_owner(self):
        self.assertEqual(self.plan(e=replace(self.e, dependency_kind="ordinary_defect")).action,
                         "return_to_responsible_department")

    def test_reject_forged_role_stale_failure_and_invalid_budget(self):
        with self.assertRaises(ValueError):
            self.plan(role="penny")
        with self.assertRaises(ValueError):
            self.plan(e=replace(self.e, failure_sha256="d"*64))
        with self.assertRaises(ValueError):
            self.plan(s=replace(self.s, attempts_used=3))
        with self.assertRaises(ValueError):
            self.plan(e=replace(self.e, owner_action="Do something"))
        with self.assertRaises(ValueError):
            self.plan(s=replace(self.s, attempts_used=1))
