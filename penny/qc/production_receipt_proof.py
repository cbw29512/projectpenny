"""Verify exact historical review receipts without performing native mutations."""
import logging

from .common import canonical_bytes, canonical_sha256
from .ollama_transport import strict_json
from .review_receipt import intent_key

logger = logging.getLogger(__name__)


def verified_result(conn, task_id, policy, event, *, now, action,
                    reconcile_review, read_private_record, result_sha256):
    """Reuse the complete native receipt reconciler before reading result data."""
    try:
        proof=reconcile_review(conn,task_id,submission_lane=policy.submission,
            review_lane=policy.review,reviewer_run_id=event.run_id,
            receipt_root=policy.receipt_root,good_root=policy.good_root,
            limits=policy.limits,now=now,read_only=True)
        if (proof.get("status"),proof.get("native_mutation"),proof.get("action"))!=(
                "reconciled",False,action):
            raise ValueError("Historical review not independently reconciled")
        key=intent_key(policy.submission.board,task_id,event.run_id)
        limits=policy.limits
        cap=limits.max_payload_bytes*(4+limits.max_criteria*limits.max_artifacts+limits.max_checks)
        raw=read_private_record(policy.receipt_root,key,max_bytes=cap)
        intent=strict_json(raw)
        result=intent["result"]
        if (canonical_bytes(intent)!=raw or intent["intent_id"]!=key
                or intent["reviewer_run_id"]!=event.run_id
                or result["task_id"]!=task_id or result_sha256(result)!=proof["result_sha256"]
                or result["result_sha256"]!=proof["result_sha256"]):
            raise ValueError("Historical review result differs from native proof")
        # Verify the exact applied receipt digest against the re-read intent.
        applied={k:proof[k] for k in ("task_id","reviewer_run_id","action","result_sha256")}
        receipt={"schema":"penny.review-applied/v1","intent_id":key,
                 "intent_sha256":canonical_sha256(intent),"native":applied}
        if canonical_sha256(receipt)!=proof["receipt_sha256"]:
            raise ValueError("Historical review receipt differs")
        return result,proof["receipt_sha256"]
    
    except Exception as exc:
        logger.warning("Historical receipt verification refused (%s)", type(exc).__name__)
        raise
