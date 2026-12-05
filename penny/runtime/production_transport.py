"""Validate the production extension without interfering with legacy telemetry."""
import json
import logging

logger = logging.getLogger(__name__)
MAX_PRODUCTION_BYTES = 48000
MAX_TASKS = 200
STALE_SECONDS = 45
TASK_FIELDS = ("board", "id", "title", "assignee", "status")
NULL_FIELDS = ("deadline_at", "artifact_count", "revision", "qc")


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise ValueError("Invalid production label")
    return value


def _integer(value):
    return type(value) is int and value >= 0


def validate_production(value, now):
    """Phase one: queue metadata only. No unauthenticated QC or artifact claims."""
    if value is None:
        return None
    try:
        if not isinstance(value, dict) or value.get("schema_version") != 1:
            raise ValueError("Invalid production schema")
        stamp = value.get("sampled_at")
        if not _integer(stamp) or not -2 <= now - stamp <= STALE_SECONDS:
            raise ValueError("Stale production sample")
        tasks = value.get("tasks")
        if not isinstance(tasks, list) or len(tasks) > MAX_TASKS:
            raise ValueError("Invalid task list")
        # Backlog is not connected yet; do not transport invented planned cards.
        if "backlog" not in value or value["backlog"] is not None:
            raise ValueError("Unsupported backlog projection")
        rows, seen = [], set()
        for task in tasks:
            if not isinstance(task, dict):
                raise ValueError("Invalid task")
            row = {key: _text(task[key]) for key in TASK_FIELDS}
            identity = (row["board"], row["id"])
            if identity in seen:
                raise ValueError("Duplicate task")
            seen.add(identity)
            started = task.get("started_at")
            if started is not None and (
                not _integer(started) or started > stamp
            ):
                raise ValueError("Invalid start time")
            row["started_at"] = started
            for key in NULL_FIELDS:
                if task.get(key) is not None:
                    raise ValueError("Unqualified evidence field")
                row[key] = None
            rows.append(row)
        result = {
            "schema_version": 1, "sampled_at": stamp,
            "tasks": rows, "backlog": None,
        }
        if len(json.dumps(result, ensure_ascii=True).encode("utf-8")) > MAX_PRODUCTION_BYTES:
            raise ValueError("Production payload exceeds byte limit")
        return result
    except Exception as exc:
        logger.warning("Production extension unavailable (%s)", type(exc).__name__)
        return None
