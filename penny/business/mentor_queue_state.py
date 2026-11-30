"""Shared state and append-only event operations for trusted mentor operators."""
import logging
import re
from uuid import UUID

from psycopg.types.json import Jsonb
from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.rest_gate import rest_closed
from .mentor_contract import route, valid_assignment
from .sticker_lesson import _report_locked
from .store import LATEST

logger = logging.getLogger(__name__)
CURRENT = """SELECT a.*,e.sequence,e.phase,e.nonce,e.advice,e.evidence_sha256
 FROM mentor_assignment a JOIN LATERAL (
 SELECT sequence,phase,nonce,advice,evidence_sha256 FROM mentor_assignment_event
 WHERE assignment_id=a.assignment_id ORDER BY sequence DESC LIMIT 1
 ) e ON true"""
ACTIVE = " WHERE e.phase IN ('queued','reserved','uncertain')"
DAILY_LIMIT = 3


def permitted(reviewer, confirmed):
    return (confirmed is True and _valid_id(reviewer)
            and all(authorize(Actor.ADMIN,cap).allowed for cap in (
                Capability.REQUEST_WORKSHOP,Capability.REVIEW_BUSINESS_EXPERIMENT,
                Capability.APPROVE_BUSINESS_MEMORY)))


def valid_key(key):
    return type(key) is str and re.fullmatch(r"[a-f0-9]{64}",key) is not None


def gate_open(conn, control, now):
    # Local inference can run concurrently; its emergency stop and rest still apply.
    gate = conn.execute("SELECT enabled,uncertain FROM inference_runtime WHERE singleton").fetchone()
    return bool(not control["paused"] and not rest_closed(control,now)
                and gate and gate["enabled"] and not gate["uncertain"])


def event(conn,key,sequence,phase,now,nonce=None,advice=None,evidence=None):
    conn.execute("""INSERT INTO mentor_assignment_event
        (assignment_id,sequence,phase,recorded_at,nonce,advice,evidence_sha256)
        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (key,sequence,phase,now,nonce,Jsonb(advice) if advice is not None else None,evidence))


def sweep(conn,now):
    """Expire unsent work; a lost dispatch is never automatically resubmitted."""
    for row in conn.execute(CURRENT+ACTIVE+" AND a.deadline<=%s",(now,)).fetchall():
        if row["phase"]=="queued":
            event(conn,row["assignment_id"],2,"canceled",now)
        elif row["phase"]=="reserved":
            event(conn,row["assignment_id"],3,"uncertain",now,row["nonce"])


def lookup(conn,key,reviewer):
    row=conn.execute(CURRENT+" WHERE a.assignment_id=%s",(key,)).fetchone()
    return row if row and row["reviewer_id"]==reviewer else None


def proposal_locked(conn,parent,target,reviewer,now):
    """Admission/dispatch must recheck exact evidence and live experiment."""
    experiment=conn.execute(LATEST+" WHERE o.id=%s",(target,)).fetchone()
    if not experiment or experiment["action"]!="started" or experiment["deadline"]<=now+5:
        return None,None
    lesson=_report_locked(conn,parent,target,reviewer,now)
    proposed=route(lesson,available=True)
    assignment=proposed["assignment"]
    return (assignment,experiment["deadline"]) if valid_assignment(assignment) else (None,None)


def receipt(status,key=None,**fields):
    return {"status":status,"assignment_id":key,**fields}
