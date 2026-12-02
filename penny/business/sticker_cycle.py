"""Resume one explicitly authorized private product cycle from durable state."""
import logging
import re

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .ceo_plan import ready
from .store import LATEST
from .sticker_quality_revision import (
    ROUTE, source_locked, target_allowed, submit_quality_revision
)
from .sticker_quality_retry import SUFFIX, submit_quality_retry
from .sticker_workshop import render_private
from .sticker_cycle_authority import Permit, active_locked

logger = logging.getLogger(__name__)


def result(status, task_id=None, digest=None):
    return {"status": status, "task_id": str(task_id) if task_id else None,
            "content_sha256": digest, "commercial_release_authorized": False}


def receipt_result(receipt, accepted):
    return result(accepted if receipt.status == "accept" else receipt.status,
                  receipt.task_id)


def tick(dsn, parent, target, *, expected_sha256, reviewer_id, confirmed=False, permit=None):
    """At most one admission or render per call; no polling or service credentials.

    Existing task keys are the durable phase markers. Every mutating adapter
    independently rechecks its own authority and provenance. A restarted
    operator can resume without a new queue, state file or duplicate task.
    """
    try:
        if (confirmed is not True
                or not all(_valid_id(v) for v in (parent, target, reviewer_id))
                or type(expected_sha256) is not str
                or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256)
                or not authorize(Actor.ADMIN, Capability.REQUEST_WORKSHOP).allowed
                or not authorize(Actor.ADMIN, Capability.REVIEW_BUSINESS_EXPERIMENT).allowed):
            return result("denied")
        with locked(dsn) as (conn, control, now):
            if permit is not None and (
                    type(permit) is not Permit or
                    (permit.parent,permit.target,permit.digest,permit.reviewer) !=
                    (parent,target,expected_sha256,reviewer_id) or
                    not active_locked(conn,control,now,permit)):
                return result("permit_required")
            source = source_locked(conn, parent, now)
            if (not source or source[1] != expected_sha256
                    or not target_allowed(conn, target, parent, source[0], source[1], reviewer_id)):
                return result("source_unavailable")
            base = "workshop:" + str(target) + ROUTE + str(parent)
            rows = conn.execute("""SELECT t.id,t.state,t.idempotency_key,w.requested_by,
                a.content_sha256 FROM work_task t JOIN workshop_task w ON w.task_id=t.id
                LEFT JOIN workshop_sticker_artifact a ON a.task_id=t.id
                WHERE t.member_id IS NULL AND w.opportunity_id=%s
                AND t.idempotency_key IN (%s,%s)""", (target,base,base+SUFFIX)).fetchall()
            if any(r["requested_by"] != reviewer_id for r in rows):
                return result("denied")
            phases = {r["idempotency_key"]:r for r in rows}
            current = phases.get(base+SUFFIX) or phases.get(base)
            if current and current["state"] in ("queued","running"):
                return result("waiting", current["id"])
            if current and current["state"] != "succeeded":
                return result("task_" + current["state"], current["id"])
            if not ready(conn, control, now):
                return result("blocked")
            opportunity = conn.execute(LATEST+" WHERE o.id=%s",(target,)).fetchone()
            if (not opportunity or opportunity["action"] != "started"
                    or opportunity["deadline"] <= now+5):
                return result("experiment_unavailable")

        args = dict(expected_sha256=expected_sha256, reviewer_id=reviewer_id, confirmed=True, permit=permit)
        if current is None:
            return receipt_result(submit_quality_revision(dsn,parent,
                followup_opportunity_id=target,**args),"redesign_queued")
        artifact = render_private(dsn,current["id"],confirmed=True,permit=permit)
        if artifact:
            return result("awaiting_quality_review",current["id"],artifact["content_sha256"])
        if permit is not None:
            # A revocation between transactions must not be reported as bad art.
            with locked(dsn) as (conn,control,now):
                if not active_locked(conn,control,now,permit):
                    return result("permit_required")
                if not ready(conn,control,now):
                    return result("blocked")
        # An invalid retry is terminal, not a reason to generate more work.
        if current["idempotency_key"] == base+SUFFIX:
            return result("correction_rejected",current["id"])
        # The retry adapter independently verifies a rejected, exact outcome.
        return receipt_result(submit_quality_retry(dsn,parent,target,**args),"correction_queued")
    except Exception as exc:
        logger.error("Private product cycle stopped (%s)",type(exc).__name__)
        raise


def permitted_tick(dsn, permit):
    """Future scoped executor entry; no implicit or automatically renewed authority."""
    if type(permit) is not Permit:
        return result("permit_required")
    return tick(dsn,permit.parent,permit.target,expected_sha256=permit.digest,
                reviewer_id=permit.reviewer,confirmed=True,permit=permit)
