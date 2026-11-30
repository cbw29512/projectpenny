"""Daily report calendar, exact review, actual CEO event counts and withdrawal."""
import unittest
from contextlib import contextmanager
from datetime import date, datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from database_fixture import DSN, DatabaseFixture
import test_ceo_plan as fixture
from penny.business.ceo_dispatch import dispatch_plan
from penny.progress.ceo_daily_state import bounds, yesterday, validate, SCHEMA, METRICS
from penny.progress.ceo_daily_report import preview, review, withdraw, browser_candidate
from penny.scheduler.storage_db import locked


class DailyStateTests(unittest.TestCase):
    def test_dst_and_strict_metric_schema(self):
        for day, seconds in [(date(2026,3,8),82800),(date(2026,11,1),90000),
                             (date(2026,11,29),86400)]:
            start,end=bounds(day)
            self.assertEqual(end-start,seconds)
            self.assertEqual(yesterday(end),day)
            report=dict(schema=SCHEMA,day=day.isoformat(),start=start,end=end,
                        metrics=dict.fromkeys(METRICS,0))
            self.assertEqual(validate(report),report)
            with self.assertRaises(ValueError):
                validate({**report,"metrics":{**report["metrics"],"secret":1}})
            with self.assertRaises(ValueError):
                validate({**report,"metrics":{**report["metrics"],"plans_held":True}})


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class DailyReportTests(DatabaseFixture):
    start=fixture.CEOPlanTests.start
    prepare=fixture.CEOPlanTests.prepare
    decide=fixture.CEOPlanTests.decide

    def test_real_decision_exact_review_and_terminal_withdrawal(self):
        _,reviewer,plan,_=self.decide(0)
        self.assertEqual(dispatch_plan(self.dsn,plan,confirmed=True).status,"held")
        with locked(self.dsn) as (conn,_,now):
            at=conn.execute("SELECT dispatched_at FROM ceo_plan_dispatch WHERE plan_id=%s",
                            (plan,)).fetchone()["dispatched_at"]
        from penny.progress.rest_schedule import ZONE
        day=datetime.fromtimestamp(at,timezone.utc).astimezone(ZONE).date()
        simulated=bounds(day)[1]+5

        @contextmanager
        def next_day(dsn):
            # Reuse real SQL and locking, only advance the report clock.
            with locked(dsn) as (conn,control,_):
                yield conn,control,simulated

        with patch("penny.progress.ceo_daily_report.locked",next_day):
            self.assertEqual(browser_candidate(self.dsn)["status"],"unavailable")
            report=preview(self.dsn)
            self.assertEqual(report["payload"]["day"],day.isoformat())
            metrics=report["payload"]["metrics"]
            self.assertEqual(metrics["plans_held"],1)
            self.assertEqual(metrics["plans_delegated"],0)
            self.assertEqual(metrics["listings_saved"],0)
            args=dict(expected_digest=report["digest"],reviewer_id=reviewer,confirmed=True)
            self.assertFalse(review(self.dsn,**(args|{"expected_digest":"0"*64})))
            self.assertTrue(review(self.dsn,**args))
            self.assertTrue(review(self.dsn,**args))
            result=browser_candidate(self.dsn)
            self.assertEqual(result["status"],"reviewed")
            self.assertEqual(result["payload"],report["payload"])
            self.assertNotIn(str(plan),str(result))
            self.assertNotIn(str(reviewer),str(result))
            self.assertTrue(withdraw(self.dsn,reviewer_id=reviewer,confirmed=True))
            self.assertFalse(review(self.dsn,**args))
            self.assertEqual(browser_candidate(self.dsn)["status"],"unavailable")
