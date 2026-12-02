"""Maker-only exact message authorization, with no network or model calls."""
import logging
from uuid import UUID

from penny.guardian.policy import identity_matches
from penny.scheduler.storage_db import locked
from .operator import approved
from .protocol import assignment, validate

logger = logging.getLogger(__name__)


def arm(dsn, ledger, key, expected, reviewer, seconds, *, confirmed=False):
    try:
        if (confirmed is not True or type(reviewer) is not UUID or not reviewer.int
                or type(seconds) is not int or not 60<=seconds<=86400
                or not identity_matches()):
            raise PermissionError("Maker permit refused")
        record = approved(ledger.read("inbox",key),expected)
        msg = validate(record["message"])
        if not assignment(msg) or msg["message_id"]!=key:
            raise ValueError("assignment identity mismatch")
        with locked(dsn) as (conn,control,now):
            if control["paused"]:
                raise PermissionError("scheduler paused")
            if conn.execute("SELECT 1 FROM work_task WHERE member_id IS NULL AND idempotency_key=%s",
                            ("mailbox:"+key,)).fetchone():
                raise ValueError("existing task requires reconciliation")
            if conn.execute("SELECT 1 FROM mailbox_work_permit WHERE message_id=%s",
                            (UUID(key),)).fetchone():
                raise ValueError("permit already recorded; no renewal")
            count=conn.execute("""SELECT count(*) AS n FROM mailbox_work_permit
                WHERE NOT revoked AND task_id IS NULL AND expires_at>%s""",(now,)).fetchone()["n"]
            if count>=3:
                raise RuntimeError("pending permit limit")
            conn.execute("""INSERT INTO mailbox_work_permit
                (message_id,inbox_sha256,prompt,reviewer_id,issued_at,expires_at)
                VALUES (%s,%s,%s,%s,%s,%s)""",
                (UUID(key),expected,msg["body"],reviewer,now,now+seconds))
        return True
    except Exception as exc:
        logger.error("Mailbox permit refused (%s)",type(exc).__name__)
        raise


def revoke(dsn, key, *, confirmed=False):
    try:
        if confirmed is not True or type(key) is not UUID or not key.int:
            raise PermissionError("explicit revocation required")
        with locked(dsn) as (conn,_,now):
            # Revocation prevents admission. Already admitted work remains
            # auditable and subject to the existing emergency-stop mechanism.
            row=conn.execute("""UPDATE mailbox_work_permit SET revoked=true
                WHERE message_id=%s AND NOT revoked RETURNING task_id""",(key,)).fetchone()
            return row is not None
    except Exception as exc:
        logger.error("Mailbox revocation failed (%s)",type(exc).__name__)
        raise


def reconcile(dsn, ledger, key):
    """Trusted operator imports the exact DB admission receipt; no new task."""
    try:
        record=ledger.read("inbox",key)
        if record is None:
            raise ValueError("inbox receipt missing")
        from .protocol import digest
        with locked(dsn) as (conn,_,now):
            row=conn.execute("""SELECT p.inbox_sha256,p.task_id,p.prompt,w.payload,w.idempotency_key
              FROM mailbox_work_permit p JOIN work_task w ON w.id=p.task_id
              WHERE p.message_id=%s AND w.member_id IS NULL""",(UUID(key),)).fetchone()
            if (not row or row["inbox_sha256"]!=digest(record)
                    or row["prompt"]!=record["message"]["body"]
                    or row["payload"]!=row["prompt"] or row["idempotency_key"]!="mailbox:"+key):
                raise ValueError("admission evidence mismatch")
            receipt={"inbox_sha256":row["inbox_sha256"],"task_id":str(row["task_id"])}
        ledger.put("admitted",key,receipt)
        return receipt
    except Exception as exc:
        logger.error("Mailbox permit reconciliation refused (%s)",type(exc).__name__)
        raise
