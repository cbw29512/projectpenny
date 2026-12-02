"""Private candidate for public CEO journal; no raw model text or identities."""
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.scheduler.storage_db import locked

logger = logging.getLogger(__name__)
SCHEMA = "penny-ceo-journal-v1"
MAX_EVENTS = 20


def journal_candidate(dsn):
    """Return factual receipt-based events, not a publication authorization."""
    try:
        if not authorize(Actor.ADMIN, Capability.REVIEW_PROGRESS_SNAPSHOT).allowed:
            return None
        with locked(dsn) as (conn, _, now):
            rows = conn.execute("""SELECT kind,occurred_at FROM (
                SELECT CASE WHEN shop_work_id IS NULL THEN 'ceo_held'
                    ELSE 'ceo_delegated' END AS kind,dispatched_at AS occurred_at
                FROM ceo_plan_dispatch
                UNION ALL
                SELECT 'listing_draft_saved',applied_at FROM shop_edit_applied
                UNION ALL
                SELECT 'ceo_plan_requested',requested_at FROM ceo_plan_task
                UNION ALL
                SELECT 'ceo_plan_unsuccessful',o.finished_at
                FROM ceo_plan_task p JOIN task_outcome o ON o.task_id=p.work_id
                WHERE o.status IN ('failed','expired','canceled')
                ) events WHERE occurred_at>0 AND occurred_at<=%s
                ORDER BY occurred_at DESC,kind LIMIT %s""", (now, MAX_EVENTS)).fetchall()
            return {"schema": SCHEMA, "status": "candidate",
                    "generated_at": now, "expires_at": now+3600,
                    "events": [{"kind": row["kind"],
                                "day_epoch": row["occurred_at"]//86400*86400}
                               for row in rows]}
    except Exception as exc:
        logger.error("CEO journal candidate unavailable (%s)", type(exc).__name__)
        raise
