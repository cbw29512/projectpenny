"""Trusted Maker permit; does not provision unattended credentials."""
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .store import LATEST

logger = logging.getLogger(__name__)
MAX_SECONDS = 86400  # Provisional maximum for private qualification only.


def arm(dsn, opportunity_id, reviewer_id, *, seconds, confirmed=False):
    try:
        if (confirmed is not True or not _valid_id(opportunity_id)
                or not _valid_id(reviewer_id) or type(seconds) is not int
                or not 1 <= seconds <= MAX_SECONDS
                or not authorize(Actor.ADMIN, Capability.REQUEST_WORKSHOP).allowed):
            return False
        with locked(dsn) as (conn, control, now):
            row = conn.execute(LATEST+" WHERE o.id=%s", (opportunity_id,)).fetchone()
            if (control["paused"] or not row or row["action"] != "started"
                    or row["category"] != "digital_product" or row["deadline"] <= now+5):
                return False
            # Never extend the approved experiment's own deadline.
            expires = min(now+seconds, row["deadline"])
            conn.execute("""INSERT INTO planner_permit
                (singleton,opportunity_id,reviewer_id,issued_at,expires_at)
                VALUES (true,%s,%s,%s,%s)
                ON CONFLICT(singleton) DO UPDATE SET
                  opportunity_id=excluded.opportunity_id,reviewer_id=excluded.reviewer_id,
                  issued_at=excluded.issued_at,expires_at=excluded.expires_at""",
                (opportunity_id, reviewer_id, now, expires))
            return True
    except Exception as exc:
        logger.error("Planner permit refused (%s)", type(exc).__name__)
        raise


def revoke(dsn):
    try:
        # Revocation is available even when the identity integrity gate fails.
        with locked(dsn) as (conn, _, _now):
            conn.execute("DELETE FROM planner_permit WHERE singleton")
        return True
    except Exception as exc:
        logger.error("Planner permit revocation failed (%s)", type(exc).__name__)
        raise
