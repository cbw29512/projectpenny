"""Reconstruct a private, evidence-bound product lesson from durable task history."""
import logging
from hashlib import sha256

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .sticker_diagnostics import rejection_codes
from .sticker_schema_recovery import recovery_context, recovery_candidate
from .sticker_review_state import read_locked

logger = logging.getLogger(__name__)
FORMAT = "penny-sticker-lesson-v1"


def _report_locked(conn, parent, target, reviewer, now):
    # Reuse exact original/retry provenance checks. No new approval or queue write.
    ctx = recovery_context(conn,parent,target,reviewer,now)
    if not ctx:
        return None
    key,prompt,digest,prior,failed_id = ctx
    failure = conn.execute("""SELECT o.result,c.result_sha256 FROM task_outcome o
        JOIN workshop_sticker_candidate c ON c.task_id=o.task_id
        WHERE o.task_id=%s AND o.status='succeeded'""",(failed_id,)).fetchone()
    if (not failure or type(failure["result"]) is not str
            or sha256(failure["result"].encode()).hexdigest()!=failure["result_sha256"]):
        return None
    codes = rejection_codes(failure["result"],prior)
    recovery = conn.execute("""SELECT t.id,t.state,t.payload,w.requested_by,w.opportunity_id,
        o.status AS outcome_status,o.result,c.result_sha256
        FROM work_task t JOIN workshop_task w ON w.task_id=t.id
        LEFT JOIN task_outcome o ON o.task_id=t.id
        LEFT JOIN workshop_sticker_candidate c ON c.task_id=t.id
        WHERE t.member_id IS NULL AND t.idempotency_key=%s""",(key,)).fetchone()
    followup = {"status":"not_requested","task_id":None,
                "result_sha256":None,"artifact_sha256":None}
    if recovery:
        if (recovery["payload"]!=prompt or recovery["requested_by"]!=reviewer
                or recovery["opportunity_id"]!=target):
            return None
        followup.update(task_id=str(recovery["id"]),status=recovery["state"])
        if recovery["state"]=="succeeded":
            raw = recovery["result"]
            if (recovery["outcome_status"]!="succeeded" or type(raw) is not str
                    or sha256(raw.encode()).hexdigest()!=recovery["result_sha256"]):
                followup["status"]="evidence_unavailable"
            else:
                followup["result_sha256"]=recovery["result_sha256"]
                if not recovery_candidate(raw,prior):
                    followup["status"]="validation_failed"
                else:
                    artifact = read_locked(conn,recovery["id"],now)
                    if not artifact or artifact["status"]=="integrity_error":
                        followup["status"]="evidence_unavailable"
                    elif artifact["status"]=="private_prototype":
                        followup.update(status="private_artwork_staged",
                            artifact_sha256=artifact["artifact"]["content_sha256"])
                    else:
                        followup["status"]="validation_passed"
    return {"format":FORMAT,"parent_task_id":str(parent),"parent_sha256":digest,
            "experiment_id":str(target),"failed_task_id":str(failed_id),
            "failed_result_sha256":failure["result_sha256"],
            "observed_failure_codes":list(codes),
            "proposed_strategy":"fixed_single_phrase_json_schema",
            "recovery":followup,
            # An observed improvement is not an approved memory or a sale.
            "memory_approved":False,"commercial_release_authorized":False}


def report(dsn,parent,target,*,reviewer_id):
    """Local operator read only; never returns raw generated text or artwork."""
    try:
        if (not all(_valid_id(v) for v in (parent,target,reviewer_id))
                or not authorize(Actor.ADMIN,Capability.REVIEW_BUSINESS_EXPERIMENT).allowed
                or not authorize(Actor.ADMIN,Capability.APPROVE_BUSINESS_MEMORY).allowed):
            return None
        with locked(dsn) as (conn,_,now):
            return _report_locked(conn,parent,target,reviewer_id,now)
    except Exception as exc:
        logger.error("Product lesson unavailable (%s)",type(exc).__name__)
        raise
