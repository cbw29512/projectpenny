"""Dispatch a CEO choice exactly once, reusing existing shop permit checks."""
import logging
from hashlib import sha256
from uuid import UUID

from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from penny.scheduler.storage_state import Receipt
from .ceo_plan import PREFIX, allowed, parse_choice, ready, options_locked
from .shop_edit_admission import request_edit_locked

logger = logging.getLogger(__name__)


def dispatch_plan(dsn, plan_id, *, confirmed=False):
    """The trusted operator delegates only a stored successful model choice."""
    try:
        if confirmed is not True or not _valid_id(plan_id) or not allowed():
            return Receipt("denied")
        with locked(dsn) as (conn, control, now):
            row = conn.execute("""SELECT p.*,w.payload,w.state,w.idempotency_key,
                o.status AS outcome_status,o.result,o.finished_at
                FROM ceo_plan_task p JOIN work_task w ON w.id=p.work_id
                LEFT JOIN task_outcome o ON o.task_id=w.id
                WHERE p.work_id=%s AND w.member_id IS NULL""", (plan_id,)).fetchone()
            if (not row or row["state"]!="succeeded" or row["outcome_status"]!="succeeded"
                    or row["idempotency_key"]!=PREFIX+str(row["hour_slot"])
                    or sha256(row["payload"].encode()).hexdigest()!=row["payload_sha256"]
                    or not row["requested_at"]<=row["finished_at"]<row["expires_at"]):
                return Receipt("outcome_unavailable")
            choice = parse_choice(row["result"], len(row["options"]))
            if choice is None:
                return Receipt("invalid_model_output")
            digest = sha256(row["result"].encode()).hexdigest()
            old = conn.execute("SELECT * FROM ceo_plan_dispatch WHERE plan_id=%s",
                               (plan_id,)).fetchone()
            if old:
                if old["result_sha256"]!=digest:
                    raise RuntimeError("CEO decision integrity mismatch")
                return Receipt("accept" if old["shop_work_id"] else "held",
                               old["shop_work_id"], True)
            if now>=row["expires_at"]:
                return Receipt("expired")
            if not ready(conn, control, now):
                return Receipt("blocked")
            if choice["choice"]==0:
                receipt = Receipt("held")
            else:
                selected = row["options"][choice["choice"]-1]
                # Reject stale listing, permit replacement, artifact change or
                # newly ineligible work. All checks and enqueue share one lock.
                current = options_locked(conn, now, row["reviewer_id"])
                if selected not in current:
                    return Receipt("stale_option")
                receipt = request_edit_locked(conn, control, now, UUID(selected["task_id"]))
                if receipt.status!="accept":
                    return receipt
                if receipt.replayed:
                    raise RuntimeError("unexpected delegated task replay")
            conn.execute("""INSERT INTO ceo_plan_dispatch
                (plan_id,shop_work_id,result_sha256,dispatched_at)
                VALUES (%s,%s,%s,%s)""", (plan_id,receipt.task_id,digest,now))
            return receipt
    except Exception as exc:
        logger.error("CEO plan dispatch refused (%s)", type(exc).__name__)
        raise
