"""Read-only comparison of recorded business trial measurements."""
import logging

from penny.guardian.policy import authorize
from penny.guardian.state import Actor,Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked

logger=logging.getLogger(__name__)


def comparison(before,after):
    """Compare matching recorded test conditions, not causal improvement."""
    base={"status":"not_comparable","count_delta":None,"direction":None,
          "causal_improvement_verified":False,"commercial_success_verified":False}
    if before is None or after is None:
        return base|{"reason":"missing_trial"}
    if before["root_id"]!=after["root_id"]:
        return base|{"reason":"different_business"}
    if before["sequence"]>=after["sequence"]:
        return base|{"reason":"wrong_order"}
    if any(r["action"]!="measured" or r["measured_count"] is None for r in (before,after)):
        return base|{"reason":"unmeasured_trial"}
    conditions=("metric","target","duration_seconds","elapsed_seconds")
    if any(before[k]!=after[k] for k in conditions):
        return base|{"reason":"different_measurement_conditions"}
    elapsed=before["elapsed_seconds"]
    if (type(elapsed) is not int or not 0<=elapsed<before["duration_seconds"]
            or before["target"]<=0):
        return base|{"reason":"invalid_measurement_conditions"}
    delta=after["measured_count"]-before["measured_count"]
    return base|{"status":"comparable_recorded_counts","reason":None,
                 "metric":before["metric"],"target":before["target"],
                 "elapsed_seconds":elapsed,
                 "before_count":before["measured_count"],
                 "after_count":after["measured_count"],
                 "before_target_met":before["measured_count"]>=before["target"],
                 "after_target_met":after["measured_count"]>=after["target"],
                 "count_delta":delta,
                 "direction":"higher" if delta>0 else "lower" if delta<0 else "unchanged"}


def compare_measurements(dsn,before_id,after_id):
    """Read only recorded facts; no review, financial or scheduling mutation."""
    try:
        if not all(_valid_id(x) for x in (before_id,after_id)) or before_id==after_id:
            raise ValueError("distinct trial identities required")
        if not authorize(Actor.ADMIN,Capability.REVIEW_BUSINESS_EXPERIMENT).allowed:
            return None
        with locked(dsn) as (conn,_,now):
            rows=conn.execute("""SELECT b.id,coalesce(l.root_id,b.id) AS root_id,
                b.metric,b.target,b.duration_seconds,e.action,e.sequence,
                e.measured_count,e.observed_at-s.recorded_at AS elapsed_seconds
                FROM business_opportunity b
                LEFT JOIN business_rank_lineage l ON l.opportunity_id=b.id
                LEFT JOIN LATERAL (SELECT action,sequence,measured_count,observed_at
                    FROM business_experiment_event WHERE opportunity_id=b.id
                    ORDER BY sequence DESC LIMIT 1) e ON true
                LEFT JOIN business_experiment_event s
                    ON s.opportunity_id=b.id AND s.action='started'
                WHERE b.id IN (%s,%s)""",(before_id,after_id)).fetchall()
            by_id={row["id"]:row for row in rows}
            # Unstarted trials have no sequence. Refuse without comparing nulls.
            a,b=by_id.get(before_id),by_id.get(after_id)
            if a and a["sequence"] is None:
                a=None
            if b and b["sequence"] is None:
                b=None
            result=comparison(a,b)
            return result|{"before_id":str(before_id),"after_id":str(after_id)}
    except Exception as exc:
        logger.error("Recorded trial comparison refused (%s)",type(exc).__name__)
        raise
