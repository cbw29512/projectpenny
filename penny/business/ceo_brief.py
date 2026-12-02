"""Private CEO brief, derived exclusively from current authoritative records."""
import logging
from collections import Counter

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.scheduler.storage_db import locked
from penny.scheduler.rest_gate import rest_closed
from penny.vault.summary import summary_locked
from penny.progress.derive import derive
from .shop_observation import observe_locked, MAX_COLLECTIONS

logger = logging.getLogger(__name__)
SCHEMA = "penny-ceo-brief-v1"


def priority(scheduler, community, shop):
    """Advisory ordering only; never grants authority or schedules a task."""
    if scheduler["paused"]:
        return "paused"
    if scheduler["inference"] != "ready":
        return "verify_inference"
    if scheduler["rest"]:
        return "respect_rest"
    if scheduler["running"] or scheduler["queued"]:
        return "finish_existing_work"
    if shop["unreviewed_quality"]:
        return "review_product_quality"
    if community["pending"]:
        return "evaluate_community_ideas"
    if shop["without_listing"]:
        return "prepare_private_listing"
    return "review_business_opportunities"


def executive_brief(dsn):
    """One consistent observation under the existing scheduler lock."""
    try:
        if not all(authorize(Actor.ADMIN, capability).allowed for capability in (
                Capability.REVIEW_BUSINESS_EXPERIMENT, Capability.REVIEW_PRODUCT_CATALOG,
                Capability.REVIEW_SUGGESTION, Capability.REVIEW_PROGRESS_SNAPSHOT,
                Capability.RECONCILE_VAULT)):
            return None
        with locked(dsn) as (conn, control, now):
            gate = conn.execute("""SELECT enabled,uncertain,cycle_token
                FROM inference_runtime WHERE singleton""").fetchone()
            # Missing/uncertain state must not appear ready.
            inference = ("ready" if gate and gate["enabled"] and not gate["uncertain"]
                         and gate["cycle_token"] is None else "blocked")
            active = conn.execute("""SELECT count(*) FILTER(WHERE state='running') AS running,
                count(*) FILTER(WHERE state='queued' AND deadline>%s) AS queued
                FROM work_task""", (now,)).fetchone()
            outcomes = conn.execute("""SELECT o.status,count(*) AS n
                FROM task_outcome o JOIN work_task w ON w.id=o.task_id
                WHERE w.member_id IS NULL AND o.finished_at>%s AND o.finished_at<=%s
                GROUP BY o.status""", (now-86400, now)).fetchall()
            scheduler = {"paused": control["paused"], "rest": rest_closed(control, now),
                         "inference": inference, **active,
                         "internal_outcomes_24h": {r["status"]: r["n"] for r in outcomes}}
            # Counts are review states, not votes, revenue or execution authority.
            rows = conn.execute("""SELECT coalesce(r.verdict,'pending') AS state,count(*) AS n
                FROM community_suggestion s LEFT JOIN community_suggestion_review r
                ON r.suggestion_id=s.id GROUP BY 1""").fetchall()
            counts = {r["state"]: r["n"] for r in rows}
            community = {k: counts.get(k, 0) for k in
                         ("pending", "eligible", "rejected", "deferred")}
            snapshot = observe_locked(conn, control, now, MAX_COLLECTIONS)
            collections = snapshot["collections"]
            prototypes = [c for c in collections if c["artifact_status"] == "private_prototype"]
            shop = {"sample_size": len(collections), "truncated": snapshot["truncated"],
                    "private_prototypes": len(prototypes),
                    "quality_states": dict(Counter(c["quality_status"] for c in collections)),
                    "unreviewed_quality": sum(c["quality_status"] == "unreviewed" for c in prototypes),
                    "listing_drafts": sum(c["listing_draft"] is not None for c in prototypes),
                    "without_listing": sum(c["listing_draft"] is None and
                                           c["quality_status"] != "revoked" for c in prototypes),
                    "sales": {"status": "unavailable"},
                    "live_checkout_authorized": False}
            ventures = derive(conn, now, finance=False, business=True)["business"]
            vault = summary_locked(conn, now)
            # Keep Founder accounting and apparent available cash out of the brief.
            penny = vault["penny"]
            finance = {"status": vault["status"] if penny else "unavailable",
                       "currency": "USD", "unit": "minor",
                       "recorded": None if penny is None else {k: penny[k] for k in (
                           "net_commercial_receipts", "operating_expenses", "payment_fees",
                           "commercial_result_after_recorded_costs")}}
            return {"schema": SCHEMA, "as_of": now, "scheduler": scheduler,
                    "community": community, "shop": shop, "finance": finance,
                    "business": ventures,
                    "agenda": priority(scheduler, community, shop),
                    "execution_authorized": False}
    except Exception as exc:
        logger.error("CEO brief refused (%s)", type(exc).__name__)
        raise
