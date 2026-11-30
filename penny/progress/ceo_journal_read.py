"""Bounded reviewed CEO explanations, independently revalidated at read time."""
import logging
import re

from penny.scheduler.storage_db import locked
from .ceo_journal_review import SCHEMA, allowed, source_locked

logger = logging.getLogger(__name__)


def reviewed_journal(dsn):
    unavailable = {"schema": SCHEMA, "status": "unavailable", "events": []}
    try:
        if not allowed():
            return unavailable
        with locked(dsn) as (conn, _, now):
            rows = conn.execute("""SELECT r.*,w.withdrawn_at FROM ceo_journal_review r
                LEFT JOIN ceo_journal_withdrawal w ON w.plan_id=r.plan_id
                ORDER BY coalesce(w.withdrawn_at,r.reviewed_at) DESC,r.plan_id
                LIMIT 20""").fetchall()
            events = []
            for row in rows:
                source = source_locked(conn,row["plan_id"],now)
                if (not source or source["source_sha256"]!=row["source_sha256"]
                        or not source["occurred_at"]<=row["reviewed_at"]<=now):
                    continue
                if row["withdrawn_at"] is not None:
                    if not row["reviewed_at"]<=row["withdrawn_at"]<=now:
                        continue
                    kind, at, summary = "corrected",row["withdrawn_at"],None
                else:
                    summary = row["summary"]
                    if not summary.strip() or not 1<=len(summary)<=300 or not re.fullmatch(r"[ -~]+",summary):
                        continue
                    kind, at = source["kind"],source["occurred_at"]
                events.append({"kind":kind,"day_epoch":at//86400*86400,
                               "summary":summary})
            if not events:
                return unavailable
            events.sort(key=lambda event:event["day_epoch"],reverse=True)
            return {"schema":SCHEMA,"status":"reviewed","generated_at":now,
                    "expires_at":now+3600,"events":events}
    except Exception as exc:
        logger.error("Reviewed CEO journal unavailable (%s)",type(exc).__name__)
        return unavailable
