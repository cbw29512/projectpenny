"""Original calculator acceptance uses native Node check and exact receipts."""
from types import SimpleNamespace as Row
import unittest
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.calculator_contract import calculator_contract, TASK, REFERENCE, CHECKS, NODE_CHECK
from penny.qc.calculator_suite import PATHS
from penny.qc.common import ValidationLimits
from penny.qc.web_review_worker import WebReviewPolicy, validate_web_policy, execute_web_review


class CalculatorNativeCoverageTests(unittest.TestCase):
    def setUp(self):
        contract=calculator_contract()
        self.lane=Row(approved_paths=PATHS,criteria=tuple(map(tuple,contract["criteria"])),
            contract_id=contract["contract_id"],contract_version=contract["contract_version"])
        self.policy=WebReviewPolicy(CHECKS,contract["semantic_map"],contract["execution_map"],
            AdapterConfig("test","a"*64,8192,False,10000,512,10000,10),"qc")
        self.limits=ValidationLimits(100000,4,10000,40000,10,10,10,10,10,500,200)

    def test_incomplete_legacy_policy_cannot_admit_actual_task(self):
        validate_web_policy(self.policy,self.lane,REFERENCE,task_id=TASK,limits=self.limits)
        for path in PATHS:
            with self.subTest(path=path):
                lane=Row(**{**vars(self.lane),"approved_paths":PATHS-{path}})
                with self.assertRaises(ValueError):
                    validate_web_policy(self.policy,lane,REFERENCE,task_id=TASK,limits=self.limits)

    def test_node_routes_to_existing_native_review_engine(self):
        record={"check_id":NODE_CHECK,"status":"failed"}
        report={"status":"failed"}
        with patch("penny.qc.web_review_worker.execute_product_review") as engine, \
             patch("penny.qc.web_review_worker.run_native_suite",
                   return_value=(record,report,"Actual failed test")) as check, \
             patch("penny.qc.web_review_worker.verify_check_log",return_value=True) as verify:
            def invoke(*args,**kwargs):
                self.assertEqual(kwargs["execute_check"](NODE_CHECK),
                                 (record,report,"Actual failed test"))
                self.assertTrue(kwargs["verify_log"](record,report,{"review_id":"r"}))
                return "native-review-result"
            engine.side_effect=invoke
            result=execute_web_review(None,TASK,submission_lane=self.lane,review_lane=None,
                reviewer_run_id=1,policy=self.policy,reference=REFERENCE,limits=self.limits,
                log_root="/log",receipt_root="/receipt",good_root="/good",
                trusted_runner=lambda raw,mode:None)
            self.assertEqual(result,"native-review-result")
            check.assert_called_once()
            verify.assert_called_once()


if __name__=="__main__":
    unittest.main()
