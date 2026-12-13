"""Independent known-answer cases and deliberate calculator defects."""
from dataclasses import replace
from fractions import Fraction
import unittest

from penny.qc.exact_numeric import compare_numbers, exact_decimal
from penny.qc.profit_oracle import ProfitInputs, expected_profit, inspect_profit

BASE = ProfitInputs("10", 100, 20, "10", "1", "100")
OBSERVED = {"gross_revenue": "1000", "percentage_fees": "100",
            "fixed_fees": "20", "total_fees": "120",
            "net_profit": "780", "margin_percent": "78"}
EXACT = {key: "0" for key in OBSERVED}


class ProfitOracleTests(unittest.TestCase):
    def test_original_business_example(self):
        expected = expected_profit(BASE)
        self.assertEqual(expected, {key: Fraction(value) for key, value in OBSERVED.items()})
        report = inspect_profit(BASE, OBSERVED, tolerances=EXACT)
        self.assertEqual(report["status"], "passed")
        self.assertFalse(report["execution_verified"])
        self.assertFalse(report["production_authorized"])

    def test_per_item_fee_defect(self):
        actual = dict(OBSERVED, fixed_fees="100", total_fees="200",
                      net_profit="700", margin_percent="70")
        report = inspect_profit(BASE, actual, tolerances=EXACT)
        self.assertEqual(report["status"], "failed")
        self.assertEqual({item["field"] for item in report["findings"]},
                         {"fixed_fees", "total_fees", "net_profit", "margin_percent"})

    def test_zero_revenue_and_negative_profit(self):
        inputs = ProfitInputs("0", 4, 2, "100", "0.5", "2.25")
        expected = expected_profit(inputs)
        self.assertEqual(expected["net_profit"], Fraction("-3.25"))
        self.assertIsNone(expected["margin_percent"])
        actual = {"gross_revenue": "0", "percentage_fees": "0",
                  "fixed_fees": "1", "total_fees": "1",
                  "net_profit": "-3.25", "margin_percent": "0"}
        self.assertEqual(inspect_profit(inputs, actual, tolerances=EXACT)["findings"],
                         [{"field": "margin_percent", "code": "expected-not-applicable"}])
        actual["margin_percent"] = None
        self.assertEqual(inspect_profit(inputs, actual, tolerances=EXACT)["status"], "passed")

    def test_fractional_amounts_and_full_platform_fee(self):
        result = expected_profit(ProfitInputs("0.10", 3, 1, "100", "0.02", "0.01"))
        self.assertEqual(result["gross_revenue"], Fraction(3, 10))
        self.assertEqual(result["net_profit"], Fraction(-3, 100))
        self.assertEqual(result["margin_percent"], Fraction(-10))

    def test_invalid_business_inputs(self):
        for changes in ({"orders": 101}, {"units_sold": -1}, {"orders": True},
                        {"platform_percent": "100.01"}, {"platform_percent": "-1"},
                        {"selling_price": "NaN"}, {"additional_expenses": "-1"}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    expected_profit(replace(BASE, **changes))


class ExactNumericTests(unittest.TestCase):
    def test_explicit_rounding_tolerance(self):
        target = {"margin": Fraction(100, 3)}
        actual = {"margin": "33.33"}
        self.assertEqual(compare_numbers(target, actual, {"margin": "0.01"}), ())
        self.assertTrue(compare_numbers(target, actual, {"margin": "0"}))

    def test_no_float_or_executable_coercion(self):
        for value in (0.1, True, "1e3", "nan", "1+2", " 1", "1"*19):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    exact_decimal(value)

    def test_invalid_and_missing_numeric_observations(self):
        expected = {"x": Fraction(1)}
        for actual, code in ((None, "missing-numeric-result"), ("NaN", "invalid-numeric-result")):
            self.assertEqual(compare_numbers(expected, {"x": actual}, {"x": "0"}),
                             ({"field": "x", "code": code},))
        with self.assertRaises(ValueError):
            compare_numbers(expected, {}, {"x": "0"})
        with self.assertRaises(ValueError):
            compare_numbers(expected, {"x": "1"}, {"x": "-1"})


if __name__ == "__main__":
    unittest.main()
