"""Prospective admission preserves historical gates and executes only pinned code."""
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.p01_edition import LIVE_P01_TASK
from penny.qc.p01_native_check import CHECK_ID, BASELINE_CHECK_ID, REVIEWED_TEST_ID, P01Reference
from penny.qc.p01_review_worker import P01ReviewPolicy, validate_p01_review_policy
from penny.qc.p01_web_contract import CONTRACT_ID, CONTRACT_VERSION, PATHS, CHECKS, CRITERIA, EXECUTION, SEMANTIC
from penny.qc.p01_reviewed_tests import INPUTS, TEST, EXTRACTOR, inspect_reviewed_tests
from test_qc_review_intake import LIMITS


class WebContractTests(unittest.TestCase):
    def setUp(self):
        self.lane = SimpleNamespace(contract_id=CONTRACT_ID,contract_version=CONTRACT_VERSION,
            approved_paths=PATHS,criteria=CRITERIA)
        self.policy = P01ReviewPolicy(CHECKS, SEMANTIC, EXECUTION,
            AdapterConfig("synthetic","c"*64,8192,True,20000,2048,20000,30),"independent-test")
        self.reference = P01Reference(b"source","a"*64,b"comparison","b"*64)

    def validate(self, policy=None, task_id=LIVE_P01_TASK):
        return validate_p01_review_policy(policy or self.policy,self.lane,limits=LIMITS,
            task_id=task_id,reference=self.reference)

    def test_explicit_prospective_policy_has_complete_coverage(self):
        self.assertEqual(self.validate(),dict(CRITERIA))

    def test_missing_execution_and_wrong_task_refused(self):
        with self.assertRaises(ValueError):
            self.validate(replace(self.policy,required_check_ids=CHECKS-{REVIEWED_TEST_ID},
                                  execution_map={"web-source":[CHECK_ID,BASELINE_CHECK_ID],
                                                 "validation":[CHECK_ID]}))
        with self.assertRaises(ValueError):
            self.validate(task_id="another-task")

    def test_historical_contract_cannot_use_prospective_checks(self):
        self.lane.contract_version = "1"
        with self.assertRaisesRegex(ValueError,"edition reconciliation"):
            self.validate()

    def test_missing_dependency_refused(self):
        self.lane.approved_paths = PATHS-{EXTRACTOR}
        with self.assertRaises(ValueError):
            self.validate()


class ReviewedTests(unittest.TestCase):
    def artifacts(self, skipped=False):
        # Synthetic test-only substitution. Production digests remain fixed.
        names = "".join(f"    def test_{n}(self):\n        self.assertTrue(True)\n"
                        for n in range(7))
        if skipped:
            names = names.replace("self.assertTrue(True)","self.skipTest('fixture')",1)
        code = ("import unittest\nclass P01SourceValidation(unittest.TestCase):\n"+names).encode()
        return {**{name:b"synthetic data" for name in INPUTS},
                TEST:code,EXTRACTOR:b"# reviewed synthetic fixture\n"}

    def test_real_subprocess_counts_seven_and_rejects_skips(self):
        for skipped in (False,True):
            with self.subTest(skipped=skipped):
                artifacts = self.artifacts(skipped)
                pins = {name:sha256(artifacts[name]).hexdigest() for name in (TEST,EXTRACTOR)}
                with patch("penny.qc.p01_reviewed_tests.APPROVED_CODE",pins):
                    report = inspect_reviewed_tests(artifacts)
                self.assertTrue(report["executed"])
                self.assertEqual(report["counts"]["tests"],7)
                self.assertEqual(report["status"],"failed" if skipped else "passed")
                self.assertFalse(report["production_authorized"])

    def test_unreviewed_script_never_executes(self):
        with patch("penny.qc.p01_reviewed_tests.subprocess.run") as runner:
            report = inspect_reviewed_tests(self.artifacts())
            runner.assert_not_called()
        self.assertFalse(report["executed"])
        self.assertEqual(report["status"],"failed")


if __name__ == "__main__":
    unittest.main()
