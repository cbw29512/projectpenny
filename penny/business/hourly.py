"""Trusted hourly admission adapter; only an already started private workshop."""
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from penny.scheduler.rest_gate import rest_closed
from .store import LATEST
from .workshop_admission import _submit_locked
from .workshop_state import PREFIX

logger = logging.getLogger(__name__)


def plan_hour(dsn, *, reviewer_id, confirmed=False, unattended=False):
    """Record one decision per DB UTC hour; never run inference or approve work."""
    try:
        decision = authorize(Actor.ADMIN, Capability.REQUEST_WORKSHOP)
        if confirmed is not True or type(unattended) is not bool or not _valid_id(reviewer_id) or not decision.allowed:
            return {"outcome": "denied", "replayed": False}
        with locked(dsn) as (conn, control, now):
            permitted = None
            if unattended:
                permit = conn.execute(
                    "SELECT * FROM planner_permit WHERE singleton"
                ).fetchone()
                if (not permit or permit["reviewer_id"] != reviewer_id
                        or not permit["issued_at"] <= now < permit["expires_at"]):
                    return {"outcome": "denied", "replayed": False}
                permitted = permit["opportunity_id"]
            slot = now // 3600
            old = conn.execute(
                "SELECT * FROM hourly_plan WHERE hour_slot=%s", (slot,)
            ).fetchone()
            if old is not None:
                # Unattended permit cannot expose another reviewer's prior decision.
                if unattended:
                    return {"outcome": "hour_already_recorded", "replayed": True}
                return dict(old, replayed=True)
            # Respect the durable runtime gates, not just scheduler admission.
            gate = conn.execute(
                "SELECT enabled,uncertain FROM inference_runtime WHERE singleton"
            ).fetchone()
            opportunity_id = task_id = None
            if control["paused"]:
                outcome = "paused"
            elif not gate or not gate["enabled"] or gate["uncertain"]:
                outcome = "blocked"
            elif rest_closed(control,now):
                outcome = "paused"  # Existing stable outcome; no extra task.
            elif conn.execute(
                """SELECT 1 FROM work_task WHERE state='running'
                   OR (state='queued' AND deadline>%s) LIMIT 1""", (now,)
            ).fetchone():
                outcome = "busy"
            else:
                # No automatic retries or revisions: any prior prototype task
                # means the Maker must review its outcome before another step.
                candidate = conn.execute(
                    "SELECT x.id FROM (" + LATEST + """) AS x
                    WHERE x.action='started' AND x.deadline>%s
                      AND x.category='digital_product'
                      AND NOT EXISTS (
                          SELECT 1 FROM workshop_task w WHERE w.opportunity_id=x.id
                      )
                      AND (%s::uuid IS NULL OR x.id=%s::uuid)
                    ORDER BY x.event_at,x.id LIMIT 1""", (now + 5, permitted, permitted)
                ).fetchone()
                outcome = "no_eligible_work"
                overdue = conn.execute(
                    "SELECT x.id FROM (" + LATEST + """) AS x
                    WHERE x.action='started' AND x.deadline<=%s
                      AND (%s::uuid IS NULL OR x.id=%s::uuid)
                    ORDER BY x.deadline,x.id LIMIT 1""", (now, permitted, permitted)
                ).fetchone()
                if overdue:
                    # Record the blocked opportunity without closing it or inventing a result.
                    outcome, opportunity_id = "overdue_review_required", overdue["id"]
                elif candidate:
                    opportunity_id = candidate["id"]
                    key = PREFIX + str(opportunity_id) + ":hourly-" + str(slot)
                    receipt = _submit_locked(
                        conn, control, now, opportunity_id, key, reviewer_id, decision
                    )
                    outcome = "admission_refused"
                    if receipt.status == "accept":
                        outcome, task_id = "scheduled", receipt.task_id
            row = conn.execute(
                """INSERT INTO hourly_plan
                   (hour_slot,recorded_at,outcome,opportunity_id,task_id)
                   VALUES (%s,%s,%s,%s,%s) RETURNING *""",
                (slot, now, outcome, opportunity_id, task_id)
            ).fetchone()
            # Consume only on admitted work, in the same locked transaction.
            if unattended and outcome == "scheduled":
                conn.execute("DELETE FROM planner_permit WHERE singleton")
            return dict(row, replayed=False)
    except Exception as exc:
        logger.error("Hourly planner failed (%s)", type(exc).__name__)
        raise
