"""Select one actual unlearned experiment without widening worker authority."""
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.rest_gate import rest_closed
from penny.scheduler.storage_db import locked
from penny.scheduler.storage_state import Receipt
from .experiment_learning import request_locked

logger = logging.getLogger(__name__)


def plan_next_lesson(dsn, *, reviewer_id, confirmed=False):
    """Trusted operator tick; one new request per UTC hour, no self-approval."""
    try:
        decision = authorize(Actor.ADMIN, Capability.APPROVE_BUSINESS_MEMORY)
        if confirmed is not True or not decision.allowed or not _valid_id(reviewer_id):
            return Receipt("denied")
        with locked(dsn) as (conn, control, now):
            gate = conn.execute(
                "SELECT enabled,uncertain FROM inference_runtime WHERE singleton"
            ).fetchone()
            if (control["paused"] or not gate or not gate["enabled"]
                    or gate["uncertain"] or rest_closed(control, now)):
                return Receipt("blocked")
            # Do not compete with an existing assignment or replay an old one.
            if conn.execute("""SELECT 1 FROM work_task WHERE state='running'
                OR (state='queued' AND deadline>%s) LIMIT 1""", (now,)).fetchone():
                return Receipt("busy")
            if conn.execute("""SELECT 1 FROM experiment_learning
                WHERE requested_at >= %s LIMIT 1""", (now//3600*3600,)).fetchone():
                return Receipt("hour_already_requested")
            # Oldest unprocessed terminal result first; never requeue a failed
            # or expired lesson automatically. Explicit reviews remain separate.
            event = conn.execute("""SELECT e.id FROM business_experiment_event e
                LEFT JOIN experiment_learning l ON l.event_id=e.id
                WHERE e.action IN ('measured','stopped','rejected')
                AND l.event_id IS NULL
                ORDER BY e.recorded_at,e.sequence LIMIT 1""").fetchone()
            if not event:
                return Receipt("no_eligible_work")
            return request_locked(conn,control,now,event["id"],reviewer_id,decision)
    except Exception as exc:
        logger.error("Learning planner refused (%s)", type(exc).__name__)
        raise
