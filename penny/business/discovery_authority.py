"""Maker-only authorization for the restricted discovery tick."""
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked

logger = logging.getLogger(__name__)
MAX_SECONDS = 86400


def arm(dsn, reviewer_id, *, seconds, confirmed=False):
    """A bounded permission, not a task admission or an approval of its output."""
    try:
        if (confirmed is not True or not _valid_id(reviewer_id)
                or type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS
                or not authorize(Actor.ADMIN, Capability.REQUEST_BUSINESS_DRAFT).allowed):
            return False
        with locked(dsn) as (conn, control, now):
            gate = conn.execute("SELECT enabled,uncertain FROM inference_runtime WHERE singleton").fetchone()
            if control["paused"] or not gate or not gate["enabled"] or gate["uncertain"]:
                return False
            conn.execute("""INSERT INTO discovery_planner_permit
                (singleton,reviewer_id,issued_at,expires_at) VALUES(true,%s,%s,%s)
                ON CONFLICT(singleton) DO UPDATE SET reviewer_id=excluded.reviewer_id,
                issued_at=excluded.issued_at,expires_at=excluded.expires_at""",
                (reviewer_id,now,now+seconds))
            return True
    except Exception as exc:
        logger.error("Discovery authorization refused (%s)",type(exc).__name__)
        raise


def revoke(dsn):
    """Always allow trusted local revocation, even if identity is unavailable."""
    try:
        with locked(dsn) as (conn,_,_now):
            conn.execute("DELETE FROM discovery_planner_permit WHERE singleton")
        return True
    except Exception as exc:
        logger.error("Discovery authorization revocation failed (%s)",type(exc).__name__)
        raise


def status(dsn):
    try:
        with locked(dsn) as (conn,_,now):
            row=conn.execute("SELECT issued_at,expires_at FROM discovery_planner_permit WHERE singleton").fetchone()
            if not row:
                return {"status":"not_armed","remaining_seconds":0}
            active=row["issued_at"]<=now<row["expires_at"]
            return {"status":"armed" if active else "expired",
                    "remaining_seconds":max(0,row["expires_at"]-now) if active else 0}
    except Exception as exc:
        logger.error("Discovery authorization status failed (%s)",type(exc).__name__)
        raise
