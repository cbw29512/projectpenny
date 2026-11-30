"""Exact-source CEO decision disclosure. No raw model output in browser snapshots."""
import logging
import re
from hashlib import sha256

from penny.business.ceo_plan import PREFIX, parse_choice
from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .timeline_state import source_digest

logger = logging.getLogger(__name__)
SCHEMA = "penny-ceo-journal-v2"


def source_locked(conn, plan_id, now):
    """Verify actual dispatch, admitted payload and stored model choice."""
    row = conn.execute("""SELECT p.hour_slot,p.options,p.payload_sha256,p.requested_at,
        p.expires_at,w.payload,w.idempotency_key,w.state,o.status,o.result,o.finished_at,
        d.shop_work_id,d.result_sha256,d.dispatched_at,s.task_id AS delegated_task
        FROM ceo_plan_task p JOIN work_task w ON w.id=p.work_id
        JOIN task_outcome o ON o.task_id=p.work_id
        JOIN ceo_plan_dispatch d ON d.plan_id=p.work_id
        LEFT JOIN shop_edit_task s ON s.work_id=d.shop_work_id
        WHERE p.work_id=%s AND w.member_id IS NULL""", (plan_id,)).fetchone()
    if (not row or row["state"]!="succeeded" or row["status"]!="succeeded"
            or row["idempotency_key"]!=PREFIX+str(row["hour_slot"])
            or sha256(row["payload"].encode()).hexdigest()!=row["payload_sha256"]
            or sha256(row["result"].encode()).hexdigest()!=row["result_sha256"]
            or not 0<row["requested_at"]<=row["finished_at"]<=row["dispatched_at"]<=now
            or row["dispatched_at"]>=row["expires_at"]):
        return None
    choice = parse_choice(row["result"], len(row["options"]))
    if choice is None:
        return None
    if choice["choice"]==0:
        if row["shop_work_id"] is not None:
            return None
        kind = "ceo_held"
    else:
        if (row["shop_work_id"] is None or str(row["delegated_task"])!=
                row["options"][choice["choice"]-1]["task_id"]):
            return None
        kind = "ceo_delegated"
    digest = source_digest({"plan_id":str(plan_id),"kind":kind,
        "result_sha256":row["result_sha256"],"payload_sha256":row["payload_sha256"],
        "shop_work_id":str(row["shop_work_id"]),"dispatched_at":row["dispatched_at"]})
    return {"kind":kind,"occurred_at":row["dispatched_at"],
            "source_sha256":digest,"reason":choice["reason"]}


def allowed():
    return authorize(Actor.ADMIN, Capability.REVIEW_PROGRESS_SNAPSHOT).allowed


def preview(dsn, plan_id):
    """Private only: show Penny's actual decision explanation to the reviewer."""
    try:
        if not _valid_id(plan_id) or not allowed():
            return None
        with locked(dsn) as (conn, _, now):
            return source_locked(conn, plan_id, now)
    except Exception as exc:
        logger.error("CEO journal preview refused (%s)", type(exc).__name__)
        raise


def review(dsn, plan_id, *, expected_digest, summary, reviewer_id, confirmed=False):
    """Approve an exact safe excerpt or paraphrase, never an automatic raw export."""
    try:
        decision = authorize(Actor.ADMIN, Capability.REVIEW_PROGRESS_SNAPSHOT)
        if (confirmed is not True or not decision.allowed or not _valid_id(plan_id)
                or not _valid_id(reviewer_id) or type(expected_digest) is not str
                or not re.fullmatch(r"[0-9a-f]{64}", expected_digest)
                or type(summary) is not str or not summary.strip()
                or not 1<=len(summary)<=300 or not re.fullmatch(r"[ -~]+",summary)):
            return False
        with locked(dsn) as (conn, _, now):
            source = source_locked(conn, plan_id, now)
            if not source or source["source_sha256"]!=expected_digest:
                return False
            if conn.execute("SELECT 1 FROM ceo_journal_withdrawal WHERE plan_id=%s",
                            (plan_id,)).fetchone():
                return False
            old = conn.execute("SELECT * FROM ceo_journal_review WHERE plan_id=%s",
                               (plan_id,)).fetchone()
            if old:
                return (old["source_sha256"],old["summary"],old["reviewer_id"])==(
                    expected_digest,summary,reviewer_id)
            conn.execute("INSERT INTO ceo_journal_review VALUES (%s,%s,%s,%s,%s,%s)",
                (plan_id,expected_digest,summary,reviewer_id,now,decision.policy_version))
            return True
    except Exception as exc:
        logger.error("CEO journal review refused (%s)", type(exc).__name__)
        raise


def withdraw(dsn, plan_id, *, reviewer_id, confirmed=False):
    """Terminal withdrawal of reviewed text, with no model call."""
    try:
        if confirmed is not True or not _valid_id(plan_id) or not _valid_id(reviewer_id) or not allowed():
            return False
        with locked(dsn) as (conn, _, now):
            if not conn.execute("SELECT 1 FROM ceo_journal_review WHERE plan_id=%s",
                                (plan_id,)).fetchone():
                return False
            conn.execute("""INSERT INTO ceo_journal_withdrawal VALUES (%s,%s,%s)
                ON CONFLICT(plan_id) DO NOTHING""",(plan_id,reviewer_id,now))
            return True
    except Exception as exc:
        logger.error("CEO journal withdrawal refused (%s)",type(exc).__name__)
        raise
