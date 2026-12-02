"""Compare only matching trial conditions; never certify causal improvement."""
import unittest
from uuid import uuid4
from penny.business.measurement_compare import comparison


class MeasurementCompareTests(unittest.TestCase):
    def setUp(self):
        self.a=dict(root_id=uuid4(),sequence=1,action="measured",
                    metric="prototype_checks_passed",target=5,
                    duration_seconds=600,elapsed_seconds=30,measured_count=3)
        self.b=self.a|{"sequence":2,"measured_count":5}

    def test_matching_recorded_counts(self):
        result=comparison(self.a,self.b)
        self.assertEqual(result["status"],"comparable_recorded_counts")
        self.assertEqual(result["count_delta"],2)
        self.assertEqual(result["direction"],"higher")
        self.assertFalse(result["before_target_met"])
        self.assertTrue(result["after_target_met"])
        self.assertFalse(result["causal_improvement_verified"])
        self.assertFalse(result["commercial_success_verified"])

    def test_different_conditions_and_unmeasured(self):
        for change,reason in (
            ({"root_id":uuid4()},"different_business"),
            ({"sequence":0},"wrong_order"),
            ({"action":"stopped","measured_count":None},"unmeasured_trial"),
            ({"metric":"qualified_interest"},"different_measurement_conditions"),
            ({"target":2},"different_measurement_conditions"),
            ({"elapsed_seconds":31},"different_measurement_conditions"),
            ({"duration_seconds":900},"different_measurement_conditions")):
            with self.subTest(change=change):
                result=comparison(self.a,self.b|change)
                self.assertEqual(result["reason"],reason)
                self.assertIsNone(result["count_delta"])

    def test_decline_tie_and_absence(self):
        self.assertEqual(comparison(self.a,self.b|{"measured_count":1})["direction"],"lower")
        self.assertEqual(comparison(self.a,self.b|{"measured_count":3})["direction"],"unchanged")
        self.assertEqual(comparison(None,self.b)["reason"],"missing_trial")
