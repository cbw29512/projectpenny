"""Trusted preparation of a single scoped correction admission ticket."""
import logging
from hashlib import sha256

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.scheduler.storage_db import locked
from .sticker_cycle_authority import Permit, active_locked
from .sticker_quality_retry import context_locked, SUFFIX
from .ceo_plan import ready

logger = logging.getLogger(__name__)


def prepare_retry(dsn, permit, *, confirmed=False):
    """Reuse the exact Python rejection validator; never take caller prompt text."""
    try:
        if (confirmed is not True or type(permit) is not Permit
                or not authorize(Actor.ADMIN, Capability.REQUEST_WORKSHOP).allowed
                or not authorize(Actor.ADMIN, Capability.REVIEW_BUSINESS_EXPERIMENT).allowed):
            return False
        with locked(dsn) as (conn, control, now):
            if not active_locked(conn,control,now,permit) or not ready(conn,control,now):
                return False
            ctx = context_locked(conn,permit.parent,permit.target,permit.reviewer,now)
            if not ctx or ctx[2] != permit.digest:
                return False
            key,payload,_,_ = ctx
            rejected = conn.execute("""SELECT t.id,c.result_sha256 FROM work_task t
                JOIN workshop_sticker_candidate c ON c.task_id=t.id
                WHERE t.member_id IS NULL AND t.idempotency_key=%s""",
                (key.removesuffix(SUFFIX),)).fetchone()
            if not rejected or len(payload)>2000:
                return False
            values = (rejected["id"],rejected["result_sha256"],payload,
                      sha256(payload.encode()).hexdigest())
            conn.execute("""INSERT INTO sticker_cycle_retry_ticket
                (permit_id,rejected_task_id,rejected_sha256,payload,payload_sha256)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT(permit_id) DO NOTHING""",
                (permit.permit_id,*values))
            row = conn.execute("""SELECT rejected_task_id,rejected_sha256,payload,payload_sha256
                FROM sticker_cycle_retry_ticket WHERE permit_id=%s""",
                (permit.permit_id,)).fetchone()
            return bool(row and tuple(row.values())==values)
    except Exception as exc:
        logger.error("Correction ticket preparation refused (%s)",type(exc).__name__)
        raise
