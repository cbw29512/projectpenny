"""Maker-only authority for one resumable private sticker development cycle."""
import logging
import re
from dataclasses import dataclass
from uuid import UUID, uuid4

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Permit:
    permit_id: UUID
    parent: UUID
    target: UUID
    digest: str
    reviewer: UUID


def active_locked(conn, control, now, permit):
    """Caller holds scheduler lock; always recheck before a permitted write."""
    if type(permit) is not Permit or control["paused"]:
        return False
    row = conn.execute("""SELECT 1 FROM sticker_cycle_permit WHERE singleton
        AND permit_id=%s AND parent_task_id=%s AND opportunity_id=%s
        AND content_sha256=%s AND reviewer_id=%s AND issued_at<=%s
        AND expires_at>%s""", (permit.permit_id, permit.parent, permit.target,
                              permit.digest, permit.reviewer, now, now)).fetchone()
    return bool(row)


def arm(dsn, parent, target, *, digest, reviewer, seconds, confirmed=False):
    """Never extend a permit silently; replace only through explicit revocation."""
    try:
        from .sticker_quality_revision import source_locked, target_allowed
        from .ceo_plan import ready
        from .store import LATEST
        if (confirmed is not True or not all(_valid_id(v) for v in (parent,target,reviewer))
                or type(seconds) is not int or not 1<=seconds<=86400
                or type(digest) is not str or not re.fullmatch(r"[a-f0-9]{64}",digest)
                or not authorize(Actor.ADMIN,Capability.REQUEST_WORKSHOP).allowed
                or not authorize(Actor.ADMIN,Capability.REVIEW_BUSINESS_EXPERIMENT).allowed):
            return None
        with locked(dsn) as (conn,control,now):
            if not ready(conn,control,now):
                return None
            source = source_locked(conn,parent,now)
            if (not source or source[1]!=digest
                    or not target_allowed(conn,target,parent,source[0],digest,reviewer)):
                return None
            row = conn.execute(LATEST+" WHERE o.id=%s",(target,)).fetchone()
            if not row or row["action"]!="started" or row["deadline"]<=now:
                return None
            permit = Permit(uuid4(),parent,target,digest,reviewer)
            inserted = conn.execute("""INSERT INTO sticker_cycle_permit
                (singleton,permit_id,parent_task_id,opportunity_id,content_sha256,
                 reviewer_id,issued_at,expires_at)
                VALUES(true,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT(singleton) DO NOTHING RETURNING permit_id""",
                (permit.permit_id,parent,target,digest,reviewer,now,
                 min(now+seconds,row["deadline"]))).fetchone()
            return permit if inserted else None
    except Exception as exc:
        logger.error("Sticker cycle permit refused (%s)",type(exc).__name__)
        raise


def revoke(dsn, permit_id, *, confirmed=False):
    """Exact nonce prevents a stale revocation from removing a new permit."""
    try:
        if confirmed is not True or not _valid_id(permit_id):
            return False
        with locked(dsn) as (conn,_,_now):
            return bool(conn.execute("""DELETE FROM sticker_cycle_permit
                WHERE singleton AND permit_id=%s RETURNING permit_id""",
                (permit_id,)).fetchone())
    except Exception as exc:
        logger.error("Sticker cycle revocation failed (%s)",type(exc).__name__)
        raise
