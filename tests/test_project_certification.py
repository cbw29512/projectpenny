"""Synthetic review tests, not live project certification."""
import unittest
from dataclasses import replace
from uuid import UUID

from penny.certification.state import Verdict
from penny.progress.project_certification import (
    Attempt, Criterion, Plan, Result, plan_digest, project_scorecard,
)

PROJECT = UUID(int=1)
REVIEWER = UUID(int=2)
PLAN = Plan(PROJECT, "a"*64, (Criterion("image", "b"*64),
                             Criterion("delivery", "c"*64)))


def review(sequence, *results, plan=PLAN):
    return Attempt(sequence, plan_digest(plan), REVIEWER, 100+sequence, results)


def result(key, verdict=Verdict.PASS):
    return Result(key, verdict, "d"*64)


class ProjectCertificationTests(unittest.TestCase):
    def test_no_evidence_is_not_pass_or_fail(self):
        self.assertEqual(project_scorecard(PLAN, ())["status"], "NOT_TESTED")
        partial = review(1, result("image"))
        self.assertEqual(project_scorecard(PLAN, (partial,))["status"], "NOT_TESTED")

    def test_every_required_criterion_must_pass(self):
        complete = review(1, result("delivery"), result("image"))
        score = project_scorecard(PLAN, (complete,))
        self.assertEqual(score["status"], "PASS")
        self.assertEqual(score["latest"]["checked"], 2)
        self.assertNotIn(str(REVIEWER), str(score))
        self.assertNotIn("d"*64, str(score))

    def test_failed_attempt_remains_after_successful_retest(self):
        fail = review(1, result("image", Verdict.FAIL))
        retry = review(2, result("image"), result("delivery"))
        self.assertEqual(project_scorecard(PLAN, (fail,))["status"], "FAIL")
        score = project_scorecard(PLAN, (fail, retry))
        self.assertEqual(score["status"], "PASS")
        self.assertEqual(score["failed_attempts"], 1)
        self.assertEqual([r["status"] for r in score["attempts"]], ["FAIL", "PASS"])

    def test_new_incomplete_attempt_does_not_inherit_pass(self):
        complete = review(1, result("image"), result("delivery"))
        incomplete = review(2, result("delivery"))
        self.assertEqual(project_scorecard(PLAN, (complete, incomplete))["status"],
                         "NOT_TESTED")

    def test_wrong_revision_or_criteria_does_not_reuse_pass(self):
        complete = review(1, result("image"), result("delivery"))
        changed = replace(PLAN, revision_sha256="e"*64)
        changed_criteria = replace(PLAN, criteria=(Criterion("image", "f"*64),
                                                  PLAN.criteria[1]))
        for plan in (changed, changed_criteria):
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                project_scorecard(plan, (complete,))

    def test_invalid_or_duplicate_evidence_rejected(self):
        for invalid in (review(1, result("image"), result("image")),
                        review(1, result("unknown")),
                        review(1, Result("image", "pass", "d"*64)),
                        review(1, Result("image", Verdict.PASS, "invalid")),
                        replace(review(1, result("image")), reviewer_id=UUID(int=0)),
                        review(2, result("image"))):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                project_scorecard(PLAN, (invalid,))

    def test_history_order_and_plan_validation(self):
        first = review(1, result("image"))
        second = replace(review(2, result("delivery")), reviewed_at=99)
        with self.assertRaises(ValueError):
            project_scorecard(PLAN, (first, second))
        with self.assertRaises(ValueError):
            project_scorecard(replace(PLAN, criteria=()), ())
        with self.assertRaises(ValueError):
            project_scorecard(replace(PLAN, criteria=(PLAN.criteria[0],)*2), ())
