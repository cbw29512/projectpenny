"""Fixed completed-day report: aggregate actual events, never inference text."""
import logging
from datetime import date, datetime, time, timedelta, timezone

from .rest_schedule import ZONE
from .timeline_state import source_digest

logger = logging.getLogger(__name__)
SCHEMA = "penny-ceo-daily-v1"
METRICS = (
    "plans_requested", "plans_delegated", "plans_held", "listings_saved",
    "internal_tasks_succeeded", "internal_tasks_failed", "internal_tasks_expired",
    "internal_tasks_canceled", "suggestions_reviewed",
)
MAX_COUNT = 2**53-1


def bounds(day):
    """Eastern calendar day, not an assumed 86400-second interval."""
    if type(day) is not date or not 2000 <= day.year <= 2099:
        raise ValueError("invalid report date")
    start = int(datetime.combine(day, time.min, ZONE).timestamp())
    end = int(datetime.combine(day+timedelta(days=1), time.min, ZONE).timestamp())
    return start, end


def yesterday(now):
    if type(now) is not int:
        raise ValueError("invalid report clock")
    return datetime.fromtimestamp(now, timezone.utc).astimezone(ZONE).date()-timedelta(days=1)


def validate(payload):
    if (type(payload) is not dict or set(payload)!={"schema","day","start","end","metrics"}
            or payload["schema"]!=SCHEMA or type(payload["day"]) is not str):
        raise ValueError("invalid report schema")
    day = date.fromisoformat(payload["day"])
    if day.isoformat()!=payload["day"] or any(type(payload[k]) is not int for k in ("start","end")):
        raise ValueError("invalid report interval")
    if (payload["start"],payload["end"])!=bounds(day):
        raise ValueError("invalid report bounds")
    metrics = payload["metrics"]
    if (type(metrics) is not dict or set(metrics)!=set(METRICS) or
            any(type(n) is not int or not 0<=n<=MAX_COUNT for n in metrics.values())):
        raise ValueError("invalid report metrics")
    return payload


def digest(payload):
    return source_digest(validate(payload))


def derive_locked(conn, now, day):
    start, end = bounds(day)
    if end>now:
        raise ValueError("incomplete business day")
    # Fixed SQL only, internal tasks exclude customer conversations.
    row = conn.execute("""WITH period AS (SELECT %s::bigint AS lo,%s::bigint AS hi)
        SELECT
        (SELECT count(*) FROM ceo_plan_task,period WHERE requested_at>=lo AND requested_at<hi) AS plans_requested,
        (SELECT count(*) FROM ceo_plan_dispatch,period WHERE dispatched_at>=lo AND dispatched_at<hi
            AND shop_work_id IS NOT NULL) AS plans_delegated,
        (SELECT count(*) FROM ceo_plan_dispatch,period WHERE dispatched_at>=lo AND dispatched_at<hi
            AND shop_work_id IS NULL) AS plans_held,
        (SELECT count(*) FROM shop_edit_applied,period WHERE applied_at>=lo AND applied_at<hi) AS listings_saved,
        (SELECT count(*) FROM community_suggestion_review,period WHERE reviewed_at>=lo AND reviewed_at<hi) AS suggestions_reviewed
        """, (start,end)).fetchone()
    outcomes = conn.execute("""SELECT o.status,count(*) AS n FROM task_outcome o
        JOIN work_task w ON w.id=o.task_id WHERE w.member_id IS NULL
        AND o.finished_at>=%s AND o.finished_at<%s GROUP BY o.status""",
        (start,end)).fetchall()
    counts = {r["status"]:r["n"] for r in outcomes}
    metrics = dict(row)
    metrics.update({"internal_tasks_"+k:counts.get(k,0) for k in
                    ("succeeded","failed","expired","canceled")})
    return validate({"schema":SCHEMA,"day":day.isoformat(),"start":start,
                     "end":end,"metrics":metrics})
