"""Trusted native text-product adapter; uses the shared product review engine."""
from dataclasses import dataclass
from hashlib import sha256
import logging
from time import time

from . import hermes_review
from .adapter_config import AdapterConfig
from .common import canonical_bytes, canonical_sha256
from .hermes_review_intake import load_native_review
from .private_record import persist_private_record
from .p01_execution_log import verify_check_log
from .product_coverage import validate_product_coverage
from .capability_inventory import supported_checks
from .product_review_worker import execute_product_review
from .text_structure_check import CHECK_ID, inspect_text, parse_text_specs
from .p01_edition import LIVE_P01_TASK

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TextReviewPolicy:
    required_check_ids: frozenset
    semantic_map: dict
    execution_map: dict
    model: AdapterConfig
    principal: str


def validate_text_policy(policy,lane,reference,*,task_id,limits):
    try:
        if task_id == LIVE_P01_TASK or type(policy) is not TextReviewPolicy:
            raise ValueError("Text contract cannot replace P01")
        approved = validate_product_coverage(policy,lane,limits=limits,
            supported_checks=supported_checks("text"),mandatory_checks=frozenset({CHECK_ID}))
        # A product contract must also explicitly inspect appropriate content.
        if not policy.semantic_map:
            raise ValueError("Text product requires independent semantic criteria")
        specs = parse_text_specs(reference,lane,limits=limits)
        return approved,specs
    except Exception as exc:
        logger.warning("Native text policy refused (%s)",type(exc).__name__)
        raise


def execute_text_review(conn,task_id,*,submission_lane,review_lane,reviewer_run_id,
                        policy,reference,limits,log_root,receipt_root,good_root,adapter=None,
                        inspection_priority=None):
    try:
        approved,specs=validate_text_policy(policy,submission_lane,reference,
                                            task_id=task_id,limits=limits)

        def execute(check_id):
            now=int(time())
            req,artifacts=load_native_review(conn,task_id,submission_lane=submission_lane,
                review_lane=review_lane,reviewer_run_id=reviewer_run_id,limits=limits,now=now)
            kb=hermes_review._kernel()
            snapshot,started=hermes_review._snapshot(kb,conn,req,review_lane,reviewer_run_id)
            if now<started or check_id!=CHECK_ID:
                raise ValueError("Invalid native text execution")
            report=inspect_text(specs,artifacts)
            finished=int(time())
            if finished<now:
                raise ValueError("Text review clock moved backward")
            identity={"review_id":req["review_id"],"task_id":task_id,
                "revision":req["submission"]["revision"],
                "manifest_sha256":req["submission"]["manifest_sha256"],"check_id":check_id}
            log={"schema":"penny.text-execution-log/v1",**identity,
                "request_sha256":canonical_sha256(req),"reviewer_run_id":reviewer_run_id,
                "finished_at":finished,"report":report}
            raw=canonical_bytes(log)
            if len(raw)>limits.max_payload_bytes:
                raise ValueError("Text execution log exceeds bound")
            log_hash=sha256(raw).hexdigest()
            persist_private_record(log_root,log_hash,raw)
            if hermes_review._snapshot(kb,conn,req,review_lane,reviewer_run_id)[0]!=snapshot:
                raise ValueError("Native review changed during text execution")
            record={**identity,"status":report["status"],"log_sha256":log_hash,"finished_at":finished}
            summary=None
            if report["status"]=="failed":
                # Bounded display diagnostic; the private log preserves all findings.
                finding=report["findings"][0]
                summary=("Text structure: "+finding["code"]+" / "+finding["path"])[:limits.max_text_chars]
            return record,report,summary

        def verify(record,report,req):
            return verify_check_log(log_root,record,report,req,
                                    reviewer_run_id=reviewer_run_id,limits=limits)

        return execute_product_review(conn,task_id,submission_lane=submission_lane,
            review_lane=review_lane,reviewer_run_id=reviewer_run_id,policy=policy,
            approved=approved,limits=limits,log_root=log_root,receipt_root=receipt_root,
            good_root=good_root,adapter=adapter,execute_check=execute,verify_log=verify,clock=time,
            inspection_priority=inspection_priority)
    except Exception as exc:
        logger.warning("Native text review stopped (%s)",type(exc).__name__)
        raise
