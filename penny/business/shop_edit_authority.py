"""Collection-specific Maker authorization for private model-authored edits."""
import logging
from uuid import uuid4

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .sticker_quality import _latest
from .sticker_review_state import read_locked

logger = logging.getLogger(__name__)
MAX_SECONDS = 86400


def arm(dsn, task_id, reviewer_id, *, seconds, confirmed=False):
    try:
        if (confirmed is not True or not _valid_id(task_id)
                or not _valid_id(reviewer_id) or type(seconds) is not int
                or not 1 <= seconds <= MAX_SECONDS
                or not authorize(Actor.ADMIN, Capability.REVIEW_PRODUCT_CATALOG).allowed):
            return False
        with locked(dsn) as (conn, control, now):
            artifact = read_locked(conn, task_id, now)
            quality = _latest(conn, task_id)
            if (control["paused"] or not artifact
                    or artifact["status"] != "private_prototype"
                    or (quality and quality["revoked"])):
                return False
            conn.execute("""INSERT INTO shop_edit_permit
                (task_id,permit_id,reviewer_id,issued_at,expires_at)
                VALUES (%s,%s,%s,%s,%s)
                ON CONFLICT(task_id) DO UPDATE SET permit_id=excluded.permit_id,
                    reviewer_id=excluded.reviewer_id,issued_at=excluded.issued_at,
                    expires_at=excluded.expires_at""",
                (task_id, uuid4(), reviewer_id, now, now+seconds))
            return True
    except Exception as exc:
        logger.error("Shop edit permit refused (%s)", type(exc).__name__)
        raise


def revoke(dsn, task_id, *, confirmed=False):
    """Trusted operator can revoke even during identity failure."""
    try:
        if confirmed is not True or not _valid_id(task_id):
            return False
        with locked(dsn) as (conn, _, _now):
            conn.execute("DELETE FROM shop_edit_permit WHERE task_id=%s", (task_id,))
            return True
    except Exception as exc:
        logger.error("Shop edit permit revocation failed (%s)", type(exc).__name__)
        raise


def active_locked(conn, task_id, now):
    return conn.execute("""SELECT * FROM shop_edit_permit
        WHERE task_id=%s AND issued_at<=%s AND expires_at>%s""",
        (task_id, now, now)).fetchone()
