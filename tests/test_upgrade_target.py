"""Upgrade funding must never infer cash or grant purchase authority."""
import unittest
from contextlib import contextmanager
from unittest.mock import Mock, patch
from uuid import uuid4
from penny.progress.upgrade_target import upgrade_target


class UpgradeTargetTests(unittest.TestCase):
    def setUp(self):
        self.request=uuid4()
        self.row=dict(cents=150000,expires_at=200,rejected=None,held=None,released=None)
        self.conn=Mock()
        self.conn.execute.return_value.fetchone.side_effect=lambda:self.row
        @contextmanager
        def lock(dsn):
            yield self.conn,{},100
        self.enterContext(patch("penny.progress.upgrade_target.locked",lock))
        self.budget=self.enterContext(patch("penny.progress.upgrade_target._budget"))

    def test_unverified_funds_not_zero_cash(self):
        self.budget.return_value=(None,0,0,False)
        result=upgrade_target("private",self.request)
        self.assertEqual(result["status"],"funding_unverified")
        self.assertIsNone(result["funding_gap_cents"])

    def test_gap_and_funded_still_not_authorized(self):
        for capacity,gap,status in ((40000,110000,"funding_gap"),
                                    (200000,0,"funded_for_review")):
            self.budget.return_value=(None,0,capacity,True)
            result=upgrade_target("private",self.request)
            self.assertEqual(result["funding_gap_cents"],gap)
            self.assertEqual(result["status"],status)
            self.assertFalse(result["purchase_authorized"])
            self.assertEqual(result["authorized_cents"],0)

    def test_expired_quote_and_reservation(self):
        self.row["expires_at"]=100
        self.assertEqual(upgrade_target("private",self.request)["status"],"quote_unavailable")
        self.budget.assert_not_called()
        self.row.update(expires_at=200,held=self.request)
        self.budget.return_value=(None,150000,0,True)
        self.assertEqual(upgrade_target("private",self.request)["status"],"reservation_requires_review")
