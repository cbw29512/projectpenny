"""Prepare a bounded follow-up draft for an explicitly selected business family."""
import json
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from penny.scheduler.storage_state import Receipt
from penny.scheduler.rest_gate import rest_closed
from .draft_admission import PROMPT, _submit_draft_locked
from .draft_state import DRAFT_PREFIX
from .store import LATEST

logger = logging.getLogger(__name__)


def followup_brief(row):
    """Only reviewed counts are supplied; never describe them as earnings."""
    facts = json.dumps(dict(title=row["title"], wins=row["score"],
                            missed=row["missed"], trials=row["trials"]),
                       ensure_ascii=True)
    return ("Propose one improved follow-up test for this business. "
            "Use existing hardware and a realistic zero-cash validation target. "
            "Address weaknesses, repeatability and positive net profit after costs. "
            "Wins are experiment targets met, not sales. "
            "Business data: " + facts)


def trial_history_locked(conn,root_id):
    """Recent measured/closed trials, not raw model output or visitor records."""
    rows=conn.execute("""SELECT b.metric,b.target,e.action,e.measured_count,
            e.recorded_at
        FROM business_opportunity b
        LEFT JOIN business_rank_lineage l ON l.opportunity_id=b.id
        JOIN LATERAL (
            SELECT action,measured_count,recorded_at
            FROM business_experiment_event WHERE opportunity_id=b.id
            ORDER BY sequence DESC LIMIT 1
        ) e ON true
        WHERE coalesce(l.root_id,b.id)=%s
            AND e.action IN ('measured','stopped','rejected')
        ORDER BY e.recorded_at DESC,b.id LIMIT 3""",(root_id,)).fetchall()
    return [dict(metric=r["metric"],target=r["target"],outcome=r["action"],
                 observed=r["measured_count"],at=r["recorded_at"]) for r in rows]


def followup_prompt(row,history):
    """Use bounded history; old records remain in the database."""
    brief=followup_brief(row)
    instruction=(" Compare the supplied trials. Do not repeat an unsuccessful "
                 "test without a changed hypothesis or new evidence. Stopped or "
                 "rejected trials are unmeasured, not failed sales. ")
    for count in range(min(3,len(history)),-1,-1):
        context=json.dumps(history[:count],ensure_ascii=True,separators=(",",":"))
        prompt=PROMPT+json.dumps(brief+instruction+"Recent trial records: "+context,
                                ensure_ascii=False)
        if len(prompt)<=2000:
            return prompt
    raise ValueError("follow-up context exceeds prompt budget")


def plan_followup(dsn, root_id, *, reviewer_id, confirmed=False):
    """Queue one private proposal; does not approve or link a resulting trial."""
    try:
        decision = authorize(Actor.ADMIN, Capability.REQUEST_BUSINESS_DRAFT)
        if (confirmed is not True or not decision.allowed
                or not _valid_id(root_id) or not _valid_id(reviewer_id)):
            return Receipt("denied")
        with locked(dsn) as (conn, control, now):
            gate = conn.execute("SELECT enabled,uncertain FROM inference_runtime WHERE singleton").fetchone()
            if control["paused"] or not gate or not gate["enabled"] or gate["uncertain"] or rest_closed(control,now):
                return Receipt("blocked")
            key = DRAFT_PREFIX + "followup-" + str(root_id) + "-" + str(now//86400)
            old = conn.execute("""SELECT t.payload,t.id,d.requested_by FROM work_task t
                JOIN business_draft_task d ON d.task_id=t.id
                WHERE t.member_id IS NULL AND t.idempotency_key=%s""",(key,)).fetchone()
            if old:
                if old["requested_by"] != reviewer_id:
                    return Receipt("idempotency_conflict")
                return Receipt("accept",old["id"],True)
            row = conn.execute("SELECT * FROM business_performance_rank WHERE root_id=%s",(root_id,)).fetchone()
            if not row:
                return Receipt("no_ranked_business")
            if conn.execute("SELECT 1 FROM ("+LATEST+""") x
                WHERE action='started' OR (coalesce(action,'proposed') IN ('proposed','approved')
                AND review_until>%s) LIMIT 1""",(now,)).fetchone():
                return Receipt("unfinished_business")
            if conn.execute("""SELECT 1 FROM business_draft_candidate c
                JOIN task_outcome o ON o.task_id=c.task_id
                LEFT JOIN business_draft_promotion p ON p.task_id=c.task_id
                LEFT JOIN business_draft_disposition d ON d.task_id=c.task_id
                WHERE p.task_id IS NULL AND d.task_id IS NULL AND o.finished_at>%s LIMIT 1""",
                (now-604800,)).fetchone():
                return Receipt("candidate_review_required")
            if conn.execute("""SELECT 1 FROM work_task WHERE state='running'
                OR (state='queued' AND deadline>%s) LIMIT 1""",(now,)).fetchone():
                return Receipt("busy")
            history=trial_history_locked(conn,root_id)
            prompt=followup_prompt(row,history)
            receipt=_submit_draft_locked(conn,control,now,key,prompt,reviewer_id,decision)
            if receipt.status=="accept":
                if receipt.replayed:
                    raise RuntimeError("unlinked follow-up")
                conn.execute("INSERT INTO business_followup_source VALUES (%s,%s)",
                             (receipt.task_id,root_id))
            return receipt
    except Exception as exc:
        logger.error("Follow-up planning refused (%s)",type(exc).__name__)
        raise
