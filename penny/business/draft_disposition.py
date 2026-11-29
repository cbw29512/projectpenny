"""Trusted terminal candidate review; no deletion, promotion or spend."""
import logging
from hashlib import sha256
from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .store import _text

logger = logging.getLogger(__name__)


def dispose(dsn, task_id, *, digest, disposition, reason, reviewer_id, confirmed=False):
    try:
        decision = authorize(Actor.ADMIN, Capability.REVIEW_BUSINESS_EXPERIMENT)
        if not decision.allowed or confirmed is not True:
            return False
        if (not _valid_id(task_id) or not _valid_id(reviewer_id)
                or disposition not in ("rejected","deferred","revise")
                or not _text(reason,1000)):
            raise ValueError("invalid candidate review")
        with locked(dsn) as (conn, _, now):
            row = conn.execute("""SELECT c.result_sha256,o.result
                FROM business_draft_candidate c JOIN task_outcome o ON o.task_id=c.task_id
                JOIN work_task t ON t.id=c.task_id
                WHERE c.task_id=%s AND t.member_id IS NULL
                AND t.state='succeeded' AND o.status='succeeded'""",(task_id,)).fetchone()
            if (not row or row["result"] is None or row["result_sha256"]!=digest
                    or sha256(row["result"].encode()).hexdigest()!=digest):
                return False
            if conn.execute("SELECT 1 FROM business_draft_promotion WHERE task_id=%s",(task_id,)).fetchone():
                return False
            old=conn.execute("SELECT * FROM business_draft_disposition WHERE task_id=%s",(task_id,)).fetchone()
            if old:
                return tuple(old[k] for k in ("result_sha256","disposition","reason","reviewer_id")) == (digest,disposition,reason,reviewer_id)
            conn.execute("INSERT INTO business_draft_disposition VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (task_id,digest,disposition,reason,reviewer_id,now,decision.policy_version))
            return True
    except Exception as exc:
        logger.error("Candidate disposition failed (%s)",type(exc).__name__)
        raise
