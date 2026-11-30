"""Decision journal binds exact source and never exports unreviewed reasons."""
import unittest
from uuid import uuid4

from database_fixture import DSN, DatabaseFixture
from test_ceo_plan import CEOPlanTests
from penny.business.ceo_dispatch import dispatch_plan
from penny.progress.ceo_journal_review import preview, review, withdraw
from penny.progress.ceo_journal_read import reviewed_journal


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class CEOJournalReviewTests(DatabaseFixture):
    start = CEOPlanTests.start
    prepare = CEOPlanTests.prepare
    decide = CEOPlanTests.decide

    def test_summary_requires_exact_review_and_withdrawal_is_terminal(self):
        _, reviewer, plan, _ = self.decide(0)
        self.assertIsNone(preview(self.dsn, plan))
        self.assertEqual(dispatch_plan(self.dsn, plan, confirmed=True).status, "held")
        source = preview(self.dsn, plan)
        self.assertEqual(source["reason"], "Prioritize original work")
        self.assertEqual(reviewed_journal(self.dsn)["status"], "unavailable")
        args = dict(expected_digest=source["source_sha256"],
                    summary="I chose to hold the current merchandising plan.",
                    reviewer_id=reviewer, confirmed=True)
        self.assertFalse(review(self.dsn, plan, **(args | {"expected_digest": "0"*64})))
        self.assertFalse(review(self.dsn, plan, **(args | {"confirmed": False})))
        self.assertFalse(review(self.dsn, plan, **(args | {"summary": "x\nsecret"})))
        self.assertTrue(review(self.dsn, plan, **args))
        self.assertTrue(review(self.dsn, plan, **args))
        self.assertFalse(review(self.dsn, plan, **(args | {"summary": "Different wording"})))
        journal = reviewed_journal(self.dsn)
        self.assertEqual(journal["status"], "reviewed")
        event = journal["events"][0]
        self.assertEqual(event["kind"], "ceo_held")
        self.assertEqual(event["summary"], args["summary"])
        for private in (str(plan), str(reviewer), source["reason"], source["source_sha256"]):
            self.assertNotIn(private, str(journal))
        self.assertTrue(withdraw(self.dsn, plan, reviewer_id=uuid4(), confirmed=True))
        self.assertFalse(review(self.dsn, plan, **args))
        corrected = reviewed_journal(self.dsn)["events"][0]
        self.assertEqual(corrected["kind"], "corrected")
        self.assertIsNone(corrected["summary"])
