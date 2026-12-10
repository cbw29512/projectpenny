"""Exercise the candidate web policy and shared native worker wiring."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import ValidationLimits
from penny.qc.web_review_worker import (
    WebReviewPolicy, CHECKS, validate_web_policy, execute_web_review)
from penny.qc.archived_browser_comparison import FUNCTIONAL_CHECK, LAYOUT_CHECK


class WebReviewTests(unittest.TestCase):
    def setUp(self):
        self.limits=ValidationLimits(100000,4,10000,40000,10,10,10,10,10,500,200)
        self.lane=SimpleNamespace(approved_paths=frozenset({"index.html"}),
                                  criteria=(("math","Correct math"),("layout","Responsive layout")))
        self.ref={"schema":"penny.profit-web-reference/v1","path":"index.html"}
        self.model=AdapterConfig("test","a"*64,8192,False,10000,512,10000,10)
        self.policy=WebReviewPolicy(CHECKS,{},{"math":[FUNCTIONAL_CHECK],
                        "layout":[LAYOUT_CHECK]},self.model,"qc")
        self.prefix="penny.qc.web_review_worker."

    def validate(self,policy=None,task="calculator"):
        return validate_web_policy(self.policy if policy is None else policy,
                                   self.lane,self.ref,task_id=task,limits=self.limits)

    def test_requires_both_checks_and_exact_artifact(self):
        approved,path=self.validate()
        self.assertEqual(path,"index.html")
        self.assertEqual(set(approved),{"math","layout"})
        with self.assertRaises(ValueError):
            self.validate(WebReviewPolicy(frozenset({FUNCTIONAL_CHECK}),{},
                self.policy.execution_map,self.model,"qc"))
        with self.assertRaises(ValueError):
            self.validate(WebReviewPolicy(CHECKS,{},{"math":[FUNCTIONAL_CHECK],
                "layout":[FUNCTIONAL_CHECK]},self.model,"qc"))
        with self.assertRaises(ValueError):
            self.validate(task="t_15b3dc44")
        self.lane.approved_paths=frozenset({"index.html","extra.js"})
        with self.assertRaises(ValueError):
            self.validate()

    def test_shared_worker_dispatch_and_log_verification(self):
        runner=lambda raw,mode: None
        record={"check_id":LAYOUT_CHECK}
        report={"status":"passed"}
        with patch(self.prefix+"execute_product_review") as engine, \
             patch(self.prefix+"run_native_browser_check",return_value=(record,report,None)) as check, \
             patch(self.prefix+"verify_check_log",return_value=True) as verify:
            def invoke(*args,**kwargs):
                self.assertEqual(kwargs["execute_check"](LAYOUT_CHECK),(record,report,None))
                self.assertTrue(kwargs["verify_log"](record,report,{"review_id":"r"}))
                return "native-result"
            engine.side_effect=invoke
            result=execute_web_review(None,"calculator",submission_lane=self.lane,
                review_lane=None,reviewer_run_id=1,policy=self.policy,reference=self.ref,
                limits=self.limits,log_root="/log",receipt_root="/receipt",
                good_root="/good",trusted_runner=runner)
            self.assertEqual(result,"native-result")
            self.assertIs(check.call_args.kwargs["trusted_runner"],runner)
            self.assertEqual(check.call_args.kwargs["path"],"index.html")
            verify.assert_called_once()

    def test_missing_runner_refused_before_engine(self):
        with patch(self.prefix+"execute_product_review") as engine:
            with self.assertRaises(ValueError):
                execute_web_review(None,"calculator",submission_lane=self.lane,
                    review_lane=None,reviewer_run_id=1,policy=self.policy,reference=self.ref,
                    limits=self.limits,log_root="/log",receipt_root="/receipt",
                    good_root="/good",trusted_runner=None)
            engine.assert_not_called()
