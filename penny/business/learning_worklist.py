"""Bounded local worklist for evidence-backed experiment learning."""
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor,Capability
from penny.scheduler.storage_db import locked

logger=logging.getLogger(__name__)


def learning_worklist(dsn):
    """Report terminal events and existing lesson state, not private text."""
    try:
        if not authorize(Actor.ADMIN,Capability.APPROVE_BUSINESS_MEMORY).allowed:
            return None
        with locked(dsn) as (conn,_,now):
            rows=conn.execute("""SELECT e.id AS event_id,b.id AS opportunity_id,
                coalesce(x.root_id,b.id) AS root_id,b.title,e.action,
                b.metric,b.target,e.measured_count,e.recorded_at,l.task_id,
                CASE WHEN l.task_id IS NULL THEN 'lesson_not_requested'
                     WHEN m.revoked_at IS NOT NULL THEN 'lesson_revoked'
                     WHEN m.expires_at<=%s THEN 'lesson_expired'
                     WHEN m.source_task_id IS NOT NULL THEN 'lesson_approved'
                     WHEN c.purged_at IS NOT NULL OR c.review_until<=to_timestamp(%s)
                        THEN 'candidate_expired'
                     WHEN c.source_task_id IS NOT NULL THEN 'candidate_review_required'
                     WHEN t.state IN ('queued','running') THEN t.state
                     ELSE 'no_candidate' END AS learning_state
                FROM business_experiment_event e
                JOIN business_opportunity b ON b.id=e.opportunity_id
                LEFT JOIN business_rank_lineage x ON x.opportunity_id=b.id
                LEFT JOIN experiment_learning l ON l.event_id=e.id
                LEFT JOIN work_task t ON t.id=l.task_id
                LEFT JOIN memory_candidate c ON c.source_task_id=l.task_id
                LEFT JOIN business_memory m ON m.source_task_id=l.task_id
                WHERE e.action IN ('measured','stopped','rejected')
                ORDER BY e.recorded_at DESC,e.sequence DESC LIMIT 20""",
                (now,now)).fetchall()
            return [dict(row) for row in rows]
    except Exception as exc:
        logger.error("Learning worklist unavailable (%s)",type(exc).__name__)
        raise
