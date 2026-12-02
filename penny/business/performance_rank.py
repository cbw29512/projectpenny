"""Reviewed stable business lineage and advisory evidence-based ranking."""
import logging
from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked

logger=logging.getLogger(__name__)


def link_trial(dsn, opportunity_id, root_id, *, reviewer_id, confirmed=False):
    """Link a new, unstarted trial to an existing stable root exactly once."""
    try:
        if confirmed is not True or not authorize(
                Actor.ADMIN, Capability.REVIEW_BUSINESS_EXPERIMENT).allowed:
            return False
        if not all(_valid_id(v) for v in (opportunity_id,root_id,reviewer_id)) or opportunity_id==root_id:
            raise ValueError("invalid business lineage")
        with locked(dsn) as (conn,_,now):
            old=conn.execute("SELECT root_id,reviewer_id FROM business_rank_lineage WHERE opportunity_id=%s",
                             (opportunity_id,)).fetchone()
            if old:
                return old["root_id"]==root_id and old["reviewer_id"]==reviewer_id
            rows=conn.execute("SELECT id,created_at FROM business_opportunity WHERE id IN (%s,%s)",
                              (opportunity_id,root_id)).fetchall()
            by_id={r["id"]:r for r in rows}
            if len(by_id)!=2 or by_id[root_id]["created_at"]>by_id[opportunity_id]["created_at"]:
                return False
            # Prevent chains, cycles and relabeling an established family.
            if conn.execute("""SELECT 1 FROM business_rank_lineage
                WHERE opportunity_id=%s OR root_id=%s LIMIT 1""",
                (root_id,opportunity_id)).fetchone():
                return False
            if conn.execute("SELECT 1 FROM business_experiment_event WHERE opportunity_id=%s",
                            (opportunity_id,)).fetchone():
                return False
            conn.execute("INSERT INTO business_rank_lineage VALUES (%s,%s,%s,%s)",
                         (opportunity_id,root_id,reviewer_id,now))
            return True
    except Exception as exc:
        logger.error("Business lineage refused (%s)",type(exc).__name__)
        raise


def ranked(dsn):
    """Success points first; newest success breaks ties, no automatic execution."""
    try:
        with locked(dsn) as (conn,_,_):
            return conn.execute("""SELECT * FROM business_performance_rank
                ORDER BY score DESC,last_success DESC NULLS LAST,created_at DESC,root_id
                LIMIT 100""").fetchall()
    except Exception as exc:
        logger.error("Business ranking unavailable (%s)",type(exc).__name__)
        raise
