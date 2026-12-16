"""Bounded native run metadata. Embedded into the existing read-only probe."""
import logging

RUN_CODES = frozenset({
    "completed", "blocked", "timed_out", "crashed", "spawn_failed",
    "changes_requested", "review_requested", "released", "reclaimed",
    "failed", "cancelled", "canceled", "interrupted",
})
CLAIM_CODES = frozenset({"none", "recorded", "inconsistent", "unknown"})
RUN_LOG = logging.getLogger("penny.dashboard.run_evidence")


def positive_int(value):
    return type(value) is int and value > 0


def project_run(conn, card, now):
    """Only read scoped native rows; never treat a claim as liveness."""
    result = {"claim": "unknown", "last_run": None}
    try:
        task = conn.execute(
            "SELECT current_run_id FROM tasks WHERE id=?", (card["id"],)
        ).fetchone()
        if task is None:
            return result
        claim = task[0]
        if claim is None:
            result["claim"] = ("inconsistent" if card["status"] == "running"
                               else "none")
        elif positive_int(claim):
            current = conn.execute(
                "SELECT ended_at FROM task_runs WHERE task_id=? AND id=?",
                (card["id"], claim),
            ).fetchone()
            result["claim"] = (
                "recorded" if current is not None and current[0] is None
                else "inconsistent"
            )
        # Take the newest ended attempt, including if another one was claimed.
        run = conn.execute(
            "SELECT id,ended_at,outcome,status FROM task_runs "
            "WHERE task_id=? AND ended_at IS NOT NULL ORDER BY id DESC LIMIT 1",
            (card["id"],),
        ).fetchone()
        if run is None:
            return result
        rid, ended, outcome, status = run
        if not positive_int(rid) or not positive_int(ended) or ended > now:
            return result
        # Never expose arbitrary database strings. Fall back to the native
        # status only when outcome is missing, not when it contradicts it.
        if isinstance(outcome, str) and outcome in RUN_CODES:
            code, source = outcome, "outcome"
        elif outcome in (None, "") and isinstance(status, str) and status in RUN_CODES:
            code, source = status, "status"
        else:
            code, source = "unknown", "unknown"
        result["last_run"] = dict(id=rid, ended_at=ended, outcome=code, source=source)
    except Exception as exc:
        RUN_LOG.warning("Native run evidence unavailable (%s)", type(exc).__name__)
        return {"claim": "unknown", "last_run": None}
    return result


def valid_run(card, now):
    """Validate untrusted remote metadata again at the dashboard boundary."""
    try:
        if card["claim"] not in CLAIM_CODES:
            return False
        row = card["last_run"]
        if row is None:
            return True
        return (
            type(row) is dict
            and set(row) == {"id", "ended_at", "outcome", "source"}
            and positive_int(row["id"])
            and positive_int(row["ended_at"])
            and row["ended_at"] <= now
            and ((row["outcome"] in RUN_CODES and row["source"] in ("outcome", "status"))
                 or (row["outcome"] == "unknown" and row["source"] == "unknown"))
        )
    except Exception as exc:
        RUN_LOG.warning("Rejected run metadata (%s)", type(exc).__name__)
        return False
