"""Micro-profit classification never equates attributed result with full profit."""
import unittest
from unittest.mock import patch
from uuid import uuid4
from penny.business.product_economics import assess_product


class EconomicsTests(unittest.TestCase):
    def test_one_cent_eligible_without_approval(self):
        with patch("penny.business.product_economics.summarize_product") as summary:
            for net,step in ((1,"verify_costs_and_repeatability"),
                             (0,"review_break_even_and_demand"),
                             (-1,"review_losses_and_revise_or_stop")):
                summary.return_value=dict(as_of=100,status="attributed_unreconciled",
                                          result={"recorded_direct_result":net})
                result=assess_product("private",uuid4())
                self.assertEqual(result["direct_result_cents"],net)
                self.assertEqual(result["next_step"],step)
                self.assertFalse(result["repeatability_verified"])
                self.assertFalse(result["full_profit_verified"])
                self.assertFalse(result["scale_authorized"])
                self.assertEqual(result["authorized_cents"],0)

    def test_missing_records_not_break_even(self):
        with patch("penny.business.product_economics.summarize_product",
                   return_value=dict(as_of=100,status="unavailable",result=None)):
            result=assess_product("private",uuid4())
            self.assertIsNone(result["direct_result_cents"])
            self.assertEqual(result["next_step"],"collect_financial_evidence")

    def test_unknown_product(self):
        with patch("penny.business.product_economics.summarize_product",return_value=None):
            self.assertIsNone(assess_product("private",uuid4()))
