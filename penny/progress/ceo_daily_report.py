"""Exact review of yesterday's CEO report; no live publication or inference."""
import logging
import re

from psycopg.types.json import Jsonb
from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .ceo_daily_state import SCHEMA, bounds, yesterday, derive_locked, digest

logger = logging.getLogger(__name__)


def allowed():
    return authorize(Actor.ADMIN, Capability.REVIEW_PROGRESS_SNAPSHOT).allowed


def preview(dsn):
    try:
        if not allowed():
            return None
        with locked(dsn) as (conn, _, now):
            report = derive_locked(conn, now, yesterday(now))
            return {"payload": report, "digest": digest(report)}
    except Exception as exc:
        logger.error("Daily report preview refused (%s)", type(exc).__name__)
        raise


def review(dsn, *, expected_digest, reviewer_id, confirmed=False):
    try:
        decision = authorize(Actor.ADMIN, Capability.REVIEW_PROGRESS_SNAPSHOT)
        if (confirmed is not True or not decision.allowed or not _valid_id(reviewer_id)
                or type(expected_digest) is not str or not re.fullmatch(r"[a-f0-9]{64}", expected_digest)):
            return False
        with locked(dsn) as (conn, _, now):
            day = yesterday(now)
            payload = derive_locked(conn, now, day)
            if digest(payload)!=expected_digest or conn.execute(
                    "SELECT 1 FROM ceo_daily_withdrawal WHERE day=%s", (day,)).fetchone():
                return False
            old = conn.execute("SELECT * FROM ceo_daily_report WHERE day=%s", (day,)).fetchone()
            if old:
                return old["payload_sha256"]==expected_digest and old["reviewer_id"]==reviewer_id
            conn.execute("INSERT INTO ceo_daily_report VALUES (%s,%s,%s,%s,%s,%s)",
                         (day,Jsonb(payload),expected_digest,reviewer_id,now,decision.policy_version))
            return True
    except Exception as exc:
        logger.error("Daily report review refused (%s)",type(exc).__name__)
        raise


def withdraw(dsn, *, reviewer_id, confirmed=False):
    try:
        if confirmed is not True or not _valid_id(reviewer_id) or not allowed():
            return False
        with locked(dsn) as (conn, _, now):
            day = yesterday(now)
            if not conn.execute("SELECT 1 FROM ceo_daily_report WHERE day=%s",(day,)).fetchone():
                return False
            conn.execute("""INSERT INTO ceo_daily_withdrawal VALUES (%s,%s,%s)
                ON CONFLICT(day) DO NOTHING""",(day,reviewer_id,now))
            return True
    except Exception as exc:
        logger.error("Daily report withdrawal refused (%s)",type(exc).__name__)
        raise


def browser_candidate(dsn):
    unavailable = {"schema": SCHEMA, "status": "unavailable"}
    try:
        if not allowed():
            return unavailable
        with locked(dsn) as (conn, _, now):
            day = yesterday(now)
            row = conn.execute("""SELECT r.* FROM ceo_daily_report r
                LEFT JOIN ceo_daily_withdrawal w ON w.day=r.day
                WHERE r.day=%s AND w.day IS NULL""",(day,)).fetchone()
            if not row or not bounds(day)[1]<=row["reviewed_at"]<=now:
                return unavailable
            if (digest(row["payload"])!=row["payload_sha256"] or
                    digest(derive_locked(conn,now,day))!=row["payload_sha256"]):
                return unavailable
            from datetime import timedelta
            expires = min(now+3600,bounds(day+timedelta(days=1))[1])
            return {"schema": SCHEMA,"status":"reviewed","generated_at":now,
                    "expires_at":expires,"payload":row["payload"]}
    except Exception as exc:
        logger.error("Daily report candidate unavailable (%s)",type(exc).__name__)
        return unavailable
