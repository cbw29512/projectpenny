"""Trusted preparation of exact artwork without staging or approving it."""
import logging
from hashlib import sha256

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.scheduler.storage_db import locked
from .ceo_plan import ready
from .sticker_cycle_authority import Permit, active_locked
from .sticker_quality_revision import ROUTE, source_locked, verify_quality_locked
from .sticker_quality_retry import SUFFIX
from .sticker_sheet import render_sticker_sheet
from .store import LATEST

logger = logging.getLogger(__name__)


def prepare_render(dsn, permit, *, confirmed=False):
    """Canonical validation and rendering; fixed latest candidate, no caller SVG."""
    try:
        if (confirmed is not True or type(permit) is not Permit
                or not authorize(Actor.ADMIN, Capability.REVIEW_BUSINESS_EXPERIMENT).allowed):
            return False
        with locked(dsn) as (conn,control,now):
            if not active_locked(conn,control,now,permit) or not ready(conn,control,now):
                return False
            source = source_locked(conn,permit.parent,now)
            experiment = conn.execute(LATEST+" WHERE o.id=%s",(permit.target,)).fetchone()
            if (not source or source[1]!=permit.digest or not experiment
                    or experiment["action"]!="started" or experiment["deadline"]<=now):
                return False
            base = "workshop:" + str(permit.target) + ROUTE + str(permit.parent)
            row = conn.execute("""SELECT t.id,t.state,t.payload,t.idempotency_key,
                w.requested_by,o.status AS outcome_status,o.result,c.result_sha256
                FROM work_task t JOIN workshop_task w ON w.task_id=t.id
                LEFT JOIN task_outcome o ON o.task_id=t.id
                LEFT JOIN workshop_sticker_candidate c ON c.task_id=t.id
                WHERE t.member_id IS NULL AND w.opportunity_id=%s
                AND t.idempotency_key IN (%s,%s)
                ORDER BY (t.idempotency_key=%s) DESC LIMIT 1""",
                (permit.target,base,base+SUFFIX,base+SUFFIX)).fetchone()
            if (not row or row["requested_by"]!=permit.reviewer
                    or row["state"]!="succeeded" or row["outcome_status"]!="succeeded"
                    or type(row["result"]) is not str
                    or sha256(row["result"].encode()).hexdigest()!=row["result_sha256"]):
                return False
            if not verify_quality_locked(conn,row["id"],row["idempotency_key"],
                                         row["payload"],row["result"],now):
                return False
            content = render_sticker_sheet(row["result"])
            if not content or len(content)>12000:
                return False
            values = (row["id"],row["result_sha256"],content,
                      sha256(content.encode()).hexdigest())
            conn.execute("""INSERT INTO sticker_cycle_render_ticket
                (permit_id,task_id,result_sha256,content,content_sha256)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT(permit_id) DO NOTHING""",
                (permit.permit_id,*values))
            ticket = conn.execute("""SELECT task_id,result_sha256,content,content_sha256
                FROM sticker_cycle_render_ticket WHERE permit_id=%s""",
                (permit.permit_id,)).fetchone()
            return bool(ticket and tuple(ticket.values())==values)
    except Exception as exc:
        logger.error("Artwork ticket preparation refused (%s)",type(exc).__name__)
        raise
