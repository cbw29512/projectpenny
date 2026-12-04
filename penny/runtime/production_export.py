"""Normalize bounded Hermes task metadata for the read-only production dashboard."""
import json
import logging
import re
import subprocess
import tempfile
import time

logger = logging.getLogger(__name__)
MAX_BYTES = 1024 * 1024
MAX_TASKS = 200


def bounded_text(value):
    # Never export task bodies, results, workspace paths or arbitrary CLI metadata.
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise ValueError("Invalid task label")
    return value


def timestamp(value, now):
    if value is None:
        return None
    if type(value) is not int or not 0 <= value <= now:
        raise ValueError("Invalid task timestamp")
    return value


def normalize_tasks(raw, board, now):
    """The installed list --json output is an array of task objects."""
    if not isinstance(raw, list) or len(raw) > MAX_TASKS:
        raise ValueError("Invalid or oversized task list")
    board = bounded_text(board)
    rows, seen = [], set()
    for task in raw:
        if not isinstance(task, dict):
            raise ValueError("Invalid task record")
        task_id = bounded_text(task["id"])
        if task_id in seen:
            raise ValueError("Duplicate task")
        seen.add(task_id)
        status = bounded_text(task["status"])
        started = timestamp(task.get("started_at"), now)
        runtime = task.get("max_runtime_seconds")
        if runtime is not None and (type(runtime) is not int or runtime <= 0):
            raise ValueError("Invalid runtime budget")
        # Configured runtime is not proof of the effective live run deadline.
        # Until authoritative run metadata is available, leave deadline unknown.
        rows.append({
            "board": board, "id": task_id,
            "title": bounded_text(task["title"]),
            "assignee": bounded_text("Unassigned" if task.get("assignee") is None else task["assignee"]),
            "status": status, "started_at": started,
            "deadline_at": None, "artifact_count": None,
            "revision": None, "qc": None,
        })
    return rows


def read_board(executable, board):
    """Return None on failure, never an apparently empty live board."""
    try:
        if not isinstance(board, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", board):
            raise ValueError("Invalid board slug")
        # Board and executable are owner configuration, not SSH client input.
        # The process has a finite deadline; temporary output avoids unbounded pipes.
        with tempfile.TemporaryFile() as output:
            subprocess.run(
                [str(executable), "kanban", "--board", board, "list", "--json"],
                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                timeout=8, check=True,
            )
            output.seek(0)
            data = output.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("Oversized task response")
        now = int(time.time())
        return {"schema_version": 1, "sampled_at": now,
                "tasks": normalize_tasks(json.loads(data), board, now),
                "backlog": None}
    except Exception as exc:
        logger.warning("Production board unavailable (%s)", type(exc).__name__)
        return None
