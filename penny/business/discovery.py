"""Bounded local idea discovery, sharing the existing draft queue."""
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
BRIEF = ("Identify one original zero-cash business opportunity or improvement. "
         "Prefer a concrete customer problem and a cheap measurable test. "
         "Suggest research needed; no external evidence is provided.")
GROWTH_BRIEF = ("Find a legal zero-cash opportunity to earn revenue for Penny\'s own "
                "hardware and model upgrades. Name the customer, paid offer, plausible "
                "route to first sale, differentiation, and a small measurable validation "
                "test feasible on current hardware. Explain assumptions and research gaps. "
                "No invented earnings, prices, hardware performance or external research. "
                "No spending, purchases, publication or outreach.")


MICRO_BRIEF = GROWTH_BRIEF + (" Favor repeatable positive net profit, even one cent per sale after all costs. "
                            "Consider simple branded stickers, printables or utilities; "
                            "avoid spam, infringement and loss-making volume.")


def plan_discovery(dsn, *, reviewer_id, confirmed=False):
    """At most one new private draft per UTC day; no self-approval.

    Existing unfinished experiments and recent unreviewed candidates take
    precedence. This is a trusted local call, not an internet research job.
    """
    try:
        decision = authorize(Actor.ADMIN, Capability.REQUEST_BUSINESS_DRAFT)
        if confirmed is not True or not _valid_id(reviewer_id) or not decision.allowed:
            return Receipt("denied")
        with locked(dsn) as (conn, control, now):
            gate = conn.execute("SELECT enabled,uncertain FROM inference_runtime WHERE singleton").fetchone()
            if control["paused"] or not gate or not gate["enabled"] or gate["uncertain"] or rest_closed(control,now):
                return Receipt("blocked")
            key = DRAFT_PREFIX + "discovery-" + str(now//86400)
            prompt = PROMPT + json.dumps(MICRO_BRIEF,ensure_ascii=False)
            if len(prompt)>2000:
                raise ValueError("discovery prompt too large")
            # Existing exact receipt is replayed via the shared admission.
            if conn.execute("SELECT 1 FROM work_task WHERE member_id IS NULL AND idempotency_key=%s",(key,)).fetchone():
                # Preserve exact replay of the previous fixed discovery brief.
                old = conn.execute("SELECT payload FROM work_task WHERE member_id IS NULL AND idempotency_key=%s",(key,)).fetchone()
                legacy = tuple(PROMPT + json.dumps(brief,ensure_ascii=False)
                               for brief in (BRIEF,GROWTH_BRIEF))
                return _submit_draft_locked(conn,control,now,key,old["payload"] if old["payload"] in legacy else prompt,reviewer_id,decision)
            if conn.execute("SELECT 1 FROM ("+LATEST+""") x
                WHERE action='started' OR
                (coalesce(action,'proposed') IN ('proposed','approved') AND review_until>%s)
                LIMIT 1""",(now,)).fetchone():
                return Receipt("unfinished_business")
            if conn.execute("""SELECT 1 FROM business_draft_candidate c
                JOIN task_outcome o ON o.task_id=c.task_id
                LEFT JOIN business_draft_promotion p ON p.task_id=c.task_id
                LEFT JOIN business_draft_disposition d ON d.task_id=c.task_id
                WHERE p.task_id IS NULL AND d.task_id IS NULL AND o.finished_at>%s LIMIT 1""",(now-604800,)).fetchone():
                return Receipt("candidate_review_required")
            if conn.execute("""SELECT 1 FROM work_task WHERE state='running'
                OR (state='queued' AND deadline>%s) LIMIT 1""",(now,)).fetchone():
                return Receipt("busy")
            return _submit_draft_locked(conn,control,now,key,prompt,reviewer_id,decision)
    except Exception as exc:
        logger.error("Discovery planning failed (%s)",type(exc).__name__)
        raise
