"""Independently reviewed mentor trial, never automatically approved memory."""
import logging
from hashlib import sha256
from uuid import UUID

from penny.scheduler.storage_db import locked
from penny.memory.evidence import fingerprint
from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from .mentor_queue_state import lookup, permitted, valid_key, receipt
from .mentor_contract import quarantine
from .mentor_wire import canonical
from .sticker_lesson import _report_locked

logger = logging.getLogger(__name__)
PROCEDURE = "fixed_single_phrase_json_schema"


def _source(conn,key,reviewer):
    row=lookup(conn,key,reviewer)
    if not row or row["phase"]!="completed" or type(row["advice"]) is not dict:
        return None
    advice=row["advice"]
    if quarantine(row["request"],{k:advice.get(k) for k in
            ("assignment_id","procedure","test_proposal")})!=advice:
        return None
    return row


def preview(dsn,key,*,reviewer_id):
    """Trusted local preview, not public content or approved knowledge."""
    try:
        if not permitted(reviewer_id,True) or not valid_key(key):
            return None
        with locked(dsn) as (conn,_,now):
            row=_source(conn,key,reviewer_id)
            if not row:
                return None
            return {"assignment_id":key,"advice":row["advice"],
                "advice_sha256":sha256(canonical(row["advice"])).hexdigest(),
                "supported_procedure":PROCEDURE,"memory_approved":False}
    except Exception as exc:
        logger.error("Mentor trial preview failed (%s)",type(exc).__name__)
        raise


def register(dsn,key,*,reviewer_id,expected_advice_sha256,procedure_id,
             evidence,confirmed=False):
    """Maker independently maps exact advice to the existing fixed procedure.

    Register before any local recovery is requested. Never execute free-form
    advice, alter the recovery prompt, or claim the mentor caused improvement.
    """
    try:
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or not valid_key(expected_advice_sha256) or procedure_id!=PROCEDURE):
            return receipt("denied")
        with locked(dsn) as (conn,_,now):
            row=_source(conn,key,reviewer_id)
            if not row or sha256(canonical(row["advice"])).hexdigest()!=expected_advice_sha256:
                return receipt("evidence_unavailable",key)
            mark=fingerprint(row["failed_task_id"],evidence)
            old=conn.execute("SELECT * FROM mentor_lesson_trial WHERE assignment_id=%s",
                             (key,)).fetchone()
            if old:
                exact=(old["advice_sha256"]==expected_advice_sha256
                    and old["procedure_id"]==procedure_id and old["reviewer_id"]==reviewer_id
                    and old["review_sha256"]==mark.digest and old["review_size"]==mark.byte_count)
                return receipt("registered" if exact else "review_conflict",key,replayed=True)
            lesson=_report_locked(conn,row["parent_task_id"],row["experiment_id"],reviewer_id,now)
            if not lesson or lesson["recovery"]["status"]!="not_requested":
                return receipt("trial_unavailable",key)
            if (lesson["failed_task_id"]!=str(row["failed_task_id"])
                    or lesson["failed_result_sha256"]!=row["request"]["failed_result_sha256"]
                    or lesson["parent_sha256"]!=row["request"]["parent_sha256"]):
                return receipt("evidence_unavailable",key)
            conn.execute("""INSERT INTO mentor_lesson_trial VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (key,expected_advice_sha256,procedure_id,reviewer_id,mark.digest,mark.byte_count,
                 now,authorize(Actor.ADMIN,Capability.APPROVE_BUSINESS_MEMORY).policy_version))
            return receipt("registered",key,replayed=False)
    except Exception as exc:
        logger.error("Mentor trial registration failed (%s)",type(exc).__name__)
        raise


def observe(dsn,key,*,reviewer_id,confirmed=False):
    """Read actual local validator evidence; retain failures as well as passes."""
    try:
        if not permitted(reviewer_id,confirmed) or not valid_key(key):
            return receipt("denied")
        with locked(dsn) as (conn,_,now):
            row=_source(conn,key,reviewer_id)
            trial=conn.execute("SELECT * FROM mentor_lesson_trial WHERE assignment_id=%s",
                               (key,)).fetchone()
            if not row or not trial or trial["reviewer_id"]!=reviewer_id:
                return receipt("trial_unavailable",key)
            old=conn.execute("SELECT * FROM mentor_lesson_observation WHERE assignment_id=%s",
                             (key,)).fetchone()
            if old:
                return receipt("observed",key,replayed=True,schema_passed=old["schema_passed"],
                               memory_approved=False)
            lesson=_report_locked(conn,row["parent_task_id"],row["experiment_id"],reviewer_id,now)
            if (not lesson or lesson["failed_result_sha256"]!=row["request"]["failed_result_sha256"]
                    or lesson["parent_sha256"]!=row["request"]["parent_sha256"]):
                return receipt("evidence_unavailable",key)
            followup=lesson["recovery"]
            if followup["status"] not in ("validation_failed","validation_passed","private_artwork_staged"):
                return receipt("observation_pending",key)
            task=UUID(followup["task_id"])
            submitted=conn.execute("SELECT submitted_at FROM work_task WHERE id=%s",(task,)).fetchone()
            if not submitted or submitted["submitted_at"]<trial["registered_at"]:
                return receipt("evidence_unavailable",key)
            passed=followup["status"]!="validation_failed"
            conn.execute("INSERT INTO mentor_lesson_observation VALUES (%s,%s,%s,%s,%s)",
                (key,task,followup["result_sha256"],passed,now))
            return receipt("observed",key,replayed=False,schema_passed=passed,memory_approved=False)
    except Exception as exc:
        logger.error("Mentor trial observation failed (%s)",type(exc).__name__)
        raise
