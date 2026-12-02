"""Read-only shortlist for deciding the next reviewed business trial."""
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.scheduler.storage_db import locked
from .store import LATEST

logger = logging.getLogger(__name__)


def next_trial_options(dsn):
    """Keep active/open experiments ahead of suggestions; never start work."""
    try:
        if not authorize(Actor.ADMIN, Capability.REVIEW_BUSINESS_EXPERIMENT).allowed:
            return None
        with locked(dsn) as (conn, control, now):
            pending = conn.execute(
                "SELECT id,action FROM (" + LATEST + """) x
                WHERE action='started' OR
                  (coalesce(action,'proposed') IN ('proposed','approved')
                   AND review_until>%s)
                ORDER BY (action='started') DESC NULLS LAST,created_at,id LIMIT 1""",
                (now,)).fetchone()
            if pending:
                return {"next_step":"review_existing_work",
                        "opportunity_id":str(pending["id"]),
                        "options":[], "execution_authorized":False}
            if control["paused"]:
                return {"next_step":"paused","options":[],
                        "execution_authorized":False}
            rows = conn.execute("""SELECT root_id,title,score,missed,trials
                FROM business_performance_rank
                ORDER BY score DESC,last_success DESC NULLS LAST,created_at DESC,root_id
                LIMIT 32""").fetchall()
            options = [{"root_id":str(row["root_id"]), "title":row["title"],
                        "score":row["score"],"missed":row["missed"],
                        "trials":row["trials"],
                        "next_step":("review_repeatability" if row["score"] else
                                     "review_new_evidence")} for row in rows]
            return {"next_step":"review_repeat_or_explore" if options else "discover",
                    "options":options,"exploration_available":True,
                    "execution_authorized":False}
    except Exception as exc:
        logger.error("Business shortlist unavailable (%s)",type(exc).__name__)
        raise
