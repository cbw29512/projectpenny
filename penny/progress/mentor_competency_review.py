"""Explicit evidence review boundary; eligibility is not memory approval."""
from hashlib import sha256
import logging

from penny.scheduler.storage_db import locked
from penny.memory.evidence import fingerprint
from penny.business.mentor_queue_state import permitted,valid_key,lookup,receipt
from penny.business.mentor_wire import canonical
from .mentor_competency_store import report_locked

logger=logging.getLogger(__name__)


def _reviewable(conn,key,reviewer):
    report=report_locked(conn,key,reviewer)
    source=lookup(conn,key,reviewer)
    if not report or report["status"]!="scored" or not source or source["phase"]!="completed":
        return None
    observation=conn.execute("""SELECT recovery_task_id,result_sha256,schema_passed
        FROM mentor_lesson_observation WHERE assignment_id=%s""",(key,)).fetchone()
    facts={"report":report,"recovery":None if not observation else {
        "task_id":str(observation["recovery_task_id"]),
        "result_sha256":observation["result_sha256"],
        "passed":observation["schema_passed"]}}
    eligible=bool(observation and observation["schema_passed"]
        and report["evidence_source"]=="scheduler_outcomes"
        and report["retention"]["treatment_correct"]==report["retention"]["attempted"]
        and report["retention"]["treatment_correct"]>report["retention"]["baseline_correct"]
        and report["practice"]["treatment_correct"]>=report["practice"]["baseline_correct"]
        and report["retention"]["treatment_failures"]==0
        and report["practice"]["treatment_failures"]==0)
    return source,facts,eligible


def preview(dsn,key,*,reviewer_id):
    """Exact review snapshot, with no claims of causal or verified model improvement."""
    try:
        if not permitted(reviewer_id,True) or not valid_key(key):
            return None
        with locked(dsn) as (conn,_,now):
            result=_reviewable(conn,key,reviewer_id)
            if not result:
                return None
            _,facts,eligible=result
            return {"facts":facts,"report_sha256":sha256(canonical(facts)).hexdigest(),
                    "candidate_criteria_met":eligible,"memory_approved":False}
    except Exception as exc:
        logger.error("Competency review preview failed (%s)",type(exc).__name__)
        raise


def review(dsn,key,*,reviewer_id,expected_report_sha256,evidence,verdict,confirmed=False):
    """Trusted Maker attests inspected evidence; never approve knowledge here.

    Evidence must include actual model/configuration identity and execution logs.
    The system binds those bytes; it cannot establish their truth automatically.
    """
    try:
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or not valid_key(expected_report_sha256)
                or verdict not in ("candidate_eligible","rejected")):
            return receipt("denied")
        with locked(dsn) as (conn,_,now):
            result=_reviewable(conn,key,reviewer_id)
            if not result:
                return receipt("review_unavailable",key)
            source,facts,eligible=result
            digest=sha256(canonical(facts)).hexdigest()
            if digest!=expected_report_sha256:
                return receipt("report_changed",key)
            mark=fingerprint(source["failed_task_id"],evidence)
            old=conn.execute("SELECT * FROM mentor_competency_review WHERE assignment_id=%s",
                             (key,)).fetchone()
            values=(digest,mark.digest,mark.byte_count,reviewer_id,verdict)
            if old:
                exact=tuple(old[k] for k in ("report_sha256","review_sha256","evidence_size",
                                            "reviewer_id","verdict"))==values
                return receipt(old["verdict"] if exact else "review_conflict",key,
                               replayed=True,memory_approved=False)
            if verdict=="candidate_eligible" and not eligible:
                return receipt("criteria_not_met",key)
            conn.execute("INSERT INTO mentor_competency_review VALUES (%s,%s,%s,%s,%s,%s,%s)",
                         (key,*values,now))
            return receipt(verdict,key,replayed=False,memory_approved=False)
    except Exception as exc:
        logger.error("Competency review failed (%s)",type(exc).__name__)
        raise
