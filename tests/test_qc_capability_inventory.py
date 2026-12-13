"""Capability projections must never confuse code support with qualification."""
import unittest

from penny.qc.capability_inventory import capabilities, coverage_report, inventory_report, supported_checks
from penny.qc.p01_edition import EDITION_CHECK_ID
from penny.qc.p01_native_check import CHECK_ID as SCRIPTURE_CHECK_ID, BASELINE_CHECK_ID, REVIEWED_TEST_ID
from penny.qc.text_structure_check import CHECK_ID as TEXT_CHECK_ID
from penny.qc.web_review_worker import CHECKS as WEB_CHECKS


class CapabilityInventoryTests(unittest.TestCase):
    def test_inventory_matches_real_adapter_ids(self):
        self.assertEqual(supported_checks("scripture"),
                         frozenset({SCRIPTURE_CHECK_ID, EDITION_CHECK_ID, BASELINE_CHECK_ID, REVIEWED_TEST_ID}))
        self.assertEqual(supported_checks("text"), frozenset({TEXT_CHECK_ID}))
        self.assertEqual(supported_checks("web"), WEB_CHECKS)
        for family in ("scripture", "text", "web"):
            for item in capabilities(family):
                self.assertTrue(item.required_inputs)
                self.assertTrue(item.limitations)

    def test_cross_family_and_future_gaps_remain_missing(self):
        report = coverage_report("text", frozenset({
            TEXT_CHECK_ID, SCRIPTURE_CHECK_ID, "browser-execution", "media-decode"}))
        self.assertEqual(report["source_supported"], [TEXT_CHECK_ID])
        self.assertEqual(report["missing"],
                         sorted([SCRIPTURE_CHECK_ID, "browser-execution", "media-decode"]))
        self.assertFalse(report["coverage_complete"])
        self.assertFalse(report["production_authorized"])

    def test_complete_source_coverage_is_not_qualification(self):
        report = coverage_report("scripture", supported_checks("scripture"))
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["qualification"], "not_established")
        self.assertFalse(report["production_authorized"])
        self.assertFalse(coverage_report("text", frozenset())["coverage_complete"])

    def test_observer_inventory_is_not_a_readiness_claim(self):
        report = inventory_report()
        self.assertEqual(set(report["families"]), {"scripture", "text", "web"})
        self.assertEqual(report["qualification"], "not_established")
        self.assertFalse(report["production_authorized"])
        for family, rows in report["families"].items():
            self.assertEqual({row["check_id"] for row in rows}, supported_checks(family))

    def test_invalid_queries_fail_closed(self):
        for family, requested in (("unknown", frozenset()),
                                  ("text", ["arbitrary"]),
                                  ("text", frozenset({"\ninvalid"}))):
            with self.subTest(family=family, requested=requested):
                with self.assertRaises(ValueError):
                    coverage_report(family, requested)


if __name__ == "__main__":
    unittest.main()
