"""Trusted P01 reviewer entry point using existing native QC components.

Only a qualified runtime with an authenticated reviewer, approved contract
and protected storage may call this. No model-facing tool or new dispatcher.
"""
from dataclasses import dataclass
import logging
from time import time

from .adapter_config import AdapterConfig
from .product_coverage import validate_product_coverage
from .capability_inventory import supported_checks
from .product_review_worker import execute_product_review
from .p01_native_check import CANDIDATE, CHECK_ID, run_native_p01_check
from .p01_edition import EDITION_CHECK_ID, LIVE_P01_TASK, LIVE_P01_PATHS, reconcile_answer_key
from .p01_execution_log import verify_check_log
from .p01_web_contract import is_web_baseline, validate_web_contract, CHECKS as WEB_CHECKS

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class P01ReviewPolicy:
    # Explicit trusted configuration, not a model-generated selection.
    required_check_ids: frozenset
    semantic_map: dict
    execution_map: dict
    model: AdapterConfig
    principal: str


def validate_p01_review_policy(policy, submission_lane, *, limits, task_id=None, reference=None):
    """Preserve specific P01 requirements atop shared product coverage."""
    try:
        if type(policy) is not P01ReviewPolicy:
            raise ValueError("Required P01 check coverage is not implemented")
        approved = validate_product_coverage(policy, submission_lane, limits=limits,
            supported_checks=supported_checks("scripture"),
            mandatory_checks=frozenset({CHECK_ID}), mandatory_paths=frozenset({CANDIDATE}))
        paths = submission_lane.approved_paths
        if is_web_baseline(submission_lane):
            validate_web_contract(policy, submission_lane, task_id, reference)
        elif task_id == LIVE_P01_TASK and (EDITION_CHECK_ID not in policy.required_check_ids
                or not LIVE_P01_PATHS.issubset(paths)):
            raise ValueError("Live P01 requires edition reconciliation and all original deliverables")
        elif (WEB_CHECKS - {CHECK_ID}) & policy.required_check_ids:
            raise ValueError("Prospective WEB checks require the exact prospective contract")
        if EDITION_CHECK_ID in policy.required_check_ids:
            if reference is None:
                raise ValueError("Independent owner answer key required")
            reconcile_answer_key(reference.owner_key, key_sha256=reference.owner_key_sha256,
                                 comparison=reference.comparison,
                                 comparison_sha256=reference.comparison_sha256)
        return approved
    except Exception as exc:
        logger.warning("P01 review policy refused (%s)", type(exc).__name__)
        raise


def execute_p01_review(conn, task_id, *, submission_lane, review_lane,
                       reviewer_run_id, policy, reference, limits, log_root,
                       receipt_root, good_root, adapter=None):
    """Adapt the existing scripture checkers to the universal pipeline."""
    try:
        approved = validate_p01_review_policy(policy, submission_lane, limits=limits,
                                               task_id=task_id, reference=reference)

        def execute(check_id):
            record, report = run_native_p01_check(conn, task_id,
                submission_lane=submission_lane, review_lane=review_lane,
                reviewer_run_id=reviewer_run_id, reference=reference,
                approved_check_ids=policy.required_check_ids, limits=limits,
                log_root=log_root, check_id=check_id)
            summary = ("P01 check failed: " + ", ".join(report["findings"])
                       if record["status"] == "failed" else None)
            return record, report, summary

        def verify(record, report, request):
            return verify_check_log(log_root, record, report, request,
                                    reviewer_run_id=reviewer_run_id, limits=limits)

        return execute_product_review(conn, task_id, submission_lane=submission_lane,
            review_lane=review_lane, reviewer_run_id=reviewer_run_id, policy=policy,
            approved=approved, limits=limits, log_root=log_root,
            receipt_root=receipt_root, good_root=good_root, adapter=adapter,
            execute_check=execute, verify_log=verify, clock=time)
    except Exception as exc:
        logger.warning("Trusted P01 reviewer stopped (%s)", type(exc).__name__)
        raise
