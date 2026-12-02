"""Bounded local shop observation; no buyer identities, raw reviews or writes."""
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.scheduler.storage_db import locked
from penny.business.sticker_review_state import read_locked
from penny.business.sticker_quality import _latest, _verdict
from penny.community.feedback_summary import summary_locked

logger = logging.getLogger(__name__)
MAX_COLLECTIONS = 20


def observe(dsn, *, limit=MAX_COLLECTIONS):
    """Read one consistent page of sticker development and reviewed demand.

    This trusted local adapter is not a model credential or hosted API.
    Unknown traffic, orders and sticker revenue stay unknown; the global
    vault is not a sticker sales ledger.
    """
    try:
        if type(limit) is not int or not 1 <= limit <= MAX_COLLECTIONS:
            raise ValueError("invalid shop observation limit")
        if not all(authorize(Actor.ADMIN, capability).allowed for capability in (
                Capability.REVIEW_PRODUCT_CATALOG, Capability.REVIEW_SUGGESTION,
                Capability.REVIEW_BUSINESS_EXPERIMENT)):
            return None
        with locked(dsn) as (conn, control, now):
            return observe_locked(conn, control, now, limit)
    except Exception as exc:
        logger.error("Shop observation refused (%s)", type(exc).__name__)
        raise


def observe_locked(conn, control, now, limit):
    """Caller holds scheduler lock; reuse existing artifact and feedback checks."""
    rows = conn.execute("""SELECT c.task_id, b.title
        FROM workshop_sticker_candidate c JOIN workshop_task w ON w.task_id=c.task_id
        JOIN business_opportunity b ON b.id=w.opportunity_id
        ORDER BY c.created_at DESC,c.task_id DESC LIMIT %s""", (limit+1,)).fetchall()
    collections = []
    for row in rows[:limit]:
        task = row["task_id"]
        artifact = read_locked(conn, task, now)
        status = artifact["status"] if artifact else "unavailable"
        latest = _latest(conn, task)
        quality = _verdict(latest)
        if status != "private_prototype" or (latest and
                latest["content_sha256"] != artifact["artifact"]["content_sha256"]):
            quality = "unavailable"
        preview = conn.execute("""SELECT p.id FROM workshop_preview p
            LEFT JOIN workshop_preview_withdrawal w ON w.preview_id=p.id
            WHERE p.task_id=%s AND p.source_format='sticker-svg-v1'
            AND p.expires_at>%s AND w.preview_id IS NULL
            ORDER BY p.reviewed_at DESC,p.id DESC LIMIT 1""", (task, now)).fetchone()
        demand = {"status": "unavailable"}
        if preview:
            aggregate = summary_locked(conn, preview["id"], now)
            if aggregate:
                demand = {k: v for k, v in aggregate.items() if k in (
                    "status", "preview_id", "preview_sha256", "eligible_count",
                    "usefulness_sum", "interest", "self_reported")}
        listing = conn.execute("""SELECT version,title,description,featured,
            display_order,content_sha256 FROM sticker_listing_version
            WHERE task_id=%s ORDER BY version DESC LIMIT 1""", (task,)).fetchone()
        draft = None
        if (listing and status == "private_prototype" and quality != "revoked"
                and listing["content_sha256"] == artifact["artifact"]["content_sha256"]):
            draft = {k: listing[k] for k in ("version", "title", "description",
                                             "featured", "display_order")}
        collections.append({
            "task_id": str(task), "title": row["title"],
            "artifact_status": status, "quality_status": quality,
            "content_sha256": artifact["artifact"]["content_sha256"]
                if status == "private_prototype" else None,
            "listing_draft": draft,
            "feedback": demand,
            "sales": {"status": "unavailable"},
            "commercial_release_authorized": False,
        })
    return {
        "schema": "penny-shop-observation-v1", "as_of": now,
        "paused": control["paused"], "truncated": len(rows) > limit,
        "collections": collections, "traffic": {"status": "unavailable"},
        "orders": {"status": "unavailable"},
        "shop_finance": {"status": "unavailable"},
        "live_checkout_authorized": False,
    }
