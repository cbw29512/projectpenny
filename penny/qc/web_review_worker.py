"""Candidate native calculator web review adapter.

The installed caller must supply an authenticated, isolated browser runner.
This module deliberately does not enable a production policy or dispatch.
"""
from dataclasses import dataclass
import logging
from time import time

from .adapter_config import AdapterConfig
from .archived_browser_comparison import CHECK_MODES
from .common import exact_object, relative_path
from .native_browser_check import run_native_browser_check
from .native_calculator_suite import run_native_suite
from .calculator_contract import TASK as CALCULATOR_TASK, NODE_CHECK, CHECKS as CALCULATOR_CHECKS, validate_lane_contract
from .p01_edition import LIVE_P01_TASK
from .p01_execution_log import verify_check_log
from .product_coverage import validate_product_coverage
from .product_review_worker import execute_product_review

logger=logging.getLogger(__name__)
CHECKS=frozenset(CHECK_MODES)


@dataclass(frozen=True)
class WebReviewPolicy:
    required_check_ids: frozenset
    semantic_map: dict
    execution_map: dict
    model: AdapterConfig
    principal: str


def validate_web_policy(policy,lane,reference,*,task_id,limits):
    """Require the existing calculator oracle and scoped layout checks."""
    try:
        if task_id==LIVE_P01_TASK or type(policy) is not WebReviewPolicy:
            raise ValueError("Invalid web review policy")
        exact_object(reference,("schema","path"),"web review reference")
        path=relative_path(reference["path"],limits)
        if task_id==CALCULATOR_TASK:
            validate_lane_contract(lane,policy,reference)
            required=CALCULATOR_CHECKS
        else:
            if (reference["schema"]!="penny.profit-web-reference/v1"
                    or not path.lower().endswith(".html")
                    or lane.approved_paths!=frozenset({path})):
                raise ValueError("Only a single self-contained calculator HTML is supported")
            required=CHECKS
        approved=validate_product_coverage(policy,lane,limits=limits,
            supported_checks=required,mandatory_checks=required,mandatory_paths=frozenset({path}))
        mapped={key for keys in policy.execution_map.values() for key in keys}
        if mapped!=required:
            raise ValueError("All web checks require explicit execution criteria")
        return approved,path
    except Exception:
        logger.exception("Native web policy refused")
        raise


def execute_web_review(conn,task_id,*,submission_lane,review_lane,reviewer_run_id,
        policy,reference,limits,log_root,receipt_root,good_root,trusted_runner,
        adapter=None):
    """Reuse native review orchestration with an installed trusted executor."""
    try:
        approved,path=validate_web_policy(policy,submission_lane,reference,
                                          task_id=task_id,limits=limits)
        if not callable(trusted_runner):
            raise ValueError("Trusted browser runner unavailable")

        def execute(check_id):
            if check_id==NODE_CHECK:
                return run_native_suite(conn,task_id,submission_lane=submission_lane,
                    review_lane=review_lane,reviewer_run_id=reviewer_run_id,
                    limits=limits,log_root=log_root)
            return run_native_browser_check(conn,task_id,submission_lane=submission_lane,
                review_lane=review_lane,reviewer_run_id=reviewer_run_id,path=path,
                check_id=check_id,limits=limits,log_root=log_root,trusted_runner=trusted_runner)

        def verify(record,report,request):
            return verify_check_log(log_root,record,report,request,
                                    reviewer_run_id=reviewer_run_id,limits=limits)

        return execute_product_review(conn,task_id,submission_lane=submission_lane,
            review_lane=review_lane,reviewer_run_id=reviewer_run_id,policy=policy,
            approved=approved,limits=limits,log_root=log_root,receipt_root=receipt_root,
            good_root=good_root,adapter=adapter,execute_check=execute,verify_log=verify,
            clock=time)
    except Exception:
        logger.exception("Native web review stopped")
        raise
