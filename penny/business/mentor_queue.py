"""Explicit local admission and one-shot reservation of evidence-only assignments."""
import logging
from uuid import uuid4

from psycopg.types.json import Jsonb
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .mentor_queue_state import (CURRENT, ACTIVE, DAILY_LIMIT, permitted,
    valid_key, gate_open, event, sweep, lookup, proposal_locked, receipt)

logger = logging.getLogger(__name__)


def admit(dsn,parent,target,*,reviewer_id,seconds=600,confirmed=False):
    """One Maker-confirmed assignment, not standing authority or network dispatch."""
    try:
        if (not permitted(reviewer_id,confirmed) or not _valid_id(parent)
                or not _valid_id(target) or type(seconds) is not int or not 60<=seconds<=3600):
            return receipt("denied")
        with locked(dsn) as (conn,control,now):
            sweep(conn,now)
            assignment,deadline=proposal_locked(conn,parent,target,reviewer_id,now)
            if not assignment:
                return receipt("evidence_unavailable")
            key=assignment["assignment_id"]
            old=lookup(conn,key,reviewer_id)
            if old:
                return receipt(old["phase"],key,replayed=True)
            if conn.execute("SELECT 1 FROM mentor_assignment WHERE failed_task_id=%s",
                            (assignment["failed_task_id"],)).fetchone():
                return receipt("idempotency_conflict")
            if not gate_open(conn,control,now):
                return receipt("blocked")
            if conn.execute(CURRENT+ACTIVE+" LIMIT 1").fetchone():
                return receipt("mentor_busy")
            if conn.execute("SELECT count(*) AS n FROM mentor_assignment WHERE admitted_at>%s",
                            (now-86400,)).fetchone()["n"]>=DAILY_LIMIT:
                return receipt("daily_limit")
            conn.execute("""INSERT INTO mentor_assignment
                (assignment_id,parent_task_id,experiment_id,failed_task_id,
                 reviewer_id,request,admitted_at,deadline,policy_version)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (key,parent,target,assignment["failed_task_id"],reviewer_id,
                 Jsonb(assignment),now,min(now+seconds,deadline),"guardian-v0.22"))
            event(conn,key,1,"queued",now)
            return receipt("queued",key,replayed=False)
    except Exception as exc:
        logger.error("Mentor admission failed (%s)",type(exc).__name__)
        raise


def reserve(dsn,key,*,reviewer_id,confirmed=False):
    """Record a unique reservation before any future transport could send."""
    try:
        if not permitted(reviewer_id,confirmed) or not valid_key(key):
            return receipt("denied")
        with locked(dsn) as (conn,control,now):
            sweep(conn,now)
            row=lookup(conn,key,reviewer_id)
            if not row:
                return receipt("not_found")
            if row["phase"]!="queued":
                # Never hand out a second dispatch payload, even after restart.
                return receipt(row["phase"],key,replayed=True)
            if not gate_open(conn,control,now):
                return receipt("blocked",key)
            assignment,_=proposal_locked(conn,row["parent_task_id"],
                row["experiment_id"],reviewer_id,now)
            if assignment!=row["request"]:
                event(conn,key,2,"canceled",now)
                return receipt("canceled",key)
            nonce=uuid4()
            event(conn,key,2,"reserved",now,nonce)
            return receipt("reserved",key,replayed=False,nonce=str(nonce),assignment=assignment,
                           deadline=row["deadline"])
    except Exception as exc:
        logger.error("Mentor reservation failed (%s)",type(exc).__name__)
        raise
