"""Conservative repeat detection for reviewed business-family follow-ups."""
import logging
import re

from penny.scheduler.storage_db import locked
from penny.memory.review import _valid_id
from penny.guardian.policy import authorize
from penny.guardian.state import Actor,Capability
from .draft_parse import parse_draft
from hashlib import sha256

logger=logging.getLogger(__name__)


def missed_hypothesis_locked(conn,root,draft):
    """Detect the same normalized hypothesis in a measured missed trial.

    Titles, easier targets and altered duration alone are not a new hypothesis.
    This deliberately does not infer semantic equivalence or treat an unmeasured
    stopped/rejected opportunity as a measured failure.
    """
    return conn.execute("""SELECT b.id AS opportunity_id,e.measured_count,b.target
        FROM business_opportunity b
        LEFT JOIN business_rank_lineage l ON l.opportunity_id=b.id
        JOIN LATERAL (
            SELECT action,measured_count FROM business_experiment_event
            WHERE opportunity_id=b.id ORDER BY sequence DESC LIMIT 1
        ) e ON true
        WHERE coalesce(l.root_id,b.id)=%s AND b.category=%s AND b.metric=%s
          AND e.action='measured' AND e.measured_count<b.target
          AND lower(btrim(regexp_replace(b.hypothesis,'[[:space:]]+',' ','g')))
              =lower(btrim(regexp_replace(%s,'[[:space:]]+',' ','g')))
        ORDER BY b.created_at DESC,b.id LIMIT 1""",
        (root,draft.category.value,draft.metric.value,draft.hypothesis)).fetchone()


def inspect(dsn,task_id,*,reviewer_id,expected_result_sha256):
    """Private advisory reason for refusal; no promotion or approval."""
    try:
        if (not _valid_id(task_id) or not _valid_id(reviewer_id)
                or type(expected_result_sha256) is not str
                or not re.fullmatch(r"[a-f0-9]{64}",expected_result_sha256)
                or not authorize(Actor.ADMIN,Capability.REVIEW_BUSINESS_EXPERIMENT).allowed):
            return None
        with locked(dsn) as (conn,_,now):
            row=conn.execute("""SELECT f.root_id,d.requested_by,c.result_sha256,o.result
                FROM business_followup_source f JOIN business_draft_task d ON d.task_id=f.task_id
                JOIN business_draft_candidate c ON c.task_id=f.task_id
                JOIN work_task t ON t.id=f.task_id
                JOIN task_outcome o ON o.task_id=f.task_id
                WHERE f.task_id=%s AND t.member_id IS NULL AND t.state='succeeded'
                AND o.status='succeeded'""",(task_id,)).fetchone()
            if (not row or row["requested_by"]!=reviewer_id
                    or row["result_sha256"]!=expected_result_sha256
                    or sha256(row["result"].encode()).hexdigest()!=expected_result_sha256):
                return None
            draft=parse_draft(row["result"])
            if draft is None:
                return None
            match=missed_hypothesis_locked(conn,row["root_id"],draft)
            return {"status":"unchanged_failed_hypothesis" if match else "no_exact_match",
                    "matched_opportunity_id":str(match["opportunity_id"]) if match else None,
                    "measured_count":match["measured_count"] if match else None,
                    "target":match["target"] if match else None,
                    "semantic_novelty_verified":False,"promotion_authorized":False}
    except Exception as exc:
        logger.error("Follow-up repeat inspection failed (%s)",type(exc).__name__)
        raise
