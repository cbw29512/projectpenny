"""Read-only, bounded snapshot of the actual Penny Hermes Kanban board."""
import json
import logging
import os
import re
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOG = logging.getLogger(__name__)
SCHEMA = "penny.dashboard-board/v1"
FILENAME = ".kanban-dashboard.json"
TASK_ID = re.compile(r"^t_[A-Za-z0-9]+$")
MAX_BYTES = 2 * 1024 * 1024
TERMINAL = frozenset({"done", "archived"})
STATUS_NAMES = {
    "triage": "Needs triage", "todo": "To do", "scheduled": "Scheduled",
    "ready": "Ready to start", "running": "Working", "blocked": "Blocked",
    "review": "Worker review", "done": "Task complete - not owner approval",
    "archived": "Archived task",
}


def normalize_tasks(raw):
    """Keep only the task identity, title, assignee and reported status."""
    if isinstance(raw, dict):
        raw = raw.get("tasks")
    if not isinstance(raw, list) or len(raw) > 5000:
        raise ValueError("Unexpected Hermes task-list response")
    tasks = {}
    for task in raw:
        if not isinstance(task, dict):
            raise ValueError("Unexpected task record")
        task_id, title, status = (task.get(key) for key in ("id", "title", "status"))
        assignee = task.get("assignee") or ""
        if (not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id)
                or task_id in tasks or not isinstance(title, str) or not title.strip()
                or not isinstance(status, str) or not re.fullmatch(r"[a-z_]{1,32}", status)
                or not isinstance(assignee, str)):
            raise ValueError("Invalid or duplicate Hermes task identity")
        tasks[task_id] = {
            "id": task_id, "title": title[:400], "status": status,
            "assignee": assignee[:100],
        }
    return tasks


def collect_board(root, hermes_bin, profile, board):
    """Call the installed CLI's read-only list command; never run work from HTTP."""
    temp = None
    try:
        result = subprocess.run(
            [str(hermes_bin), "-p", profile, "kanban", "--board", board, "list", "--json"],
            check=True, capture_output=True, timeout=20,
        )
        if len(result.stdout) > MAX_BYTES:
            raise ValueError("Hermes task response too large")
        tasks = normalize_tasks(json.loads(result.stdout))
        snapshot = {
            "schema": SCHEMA, "board": board,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "tasks": list(tasks.values()),
        }
        # The private snapshot is replaced atomically: HTML reads never see half a board.
        target = Path(root).resolve(strict=True) / FILENAME
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         prefix=".board-", delete=False) as stream:
            temp = Path(stream.name)
            json.dump(snapshot, stream)
            stream.write("\n")
        os.replace(str(temp), str(target))
        LOG.info("Dashboard board snapshot refreshed: %d tasks", len(tasks))
        return len(tasks)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        LOG.exception("Cannot refresh the dashboard board; keeping last verified snapshot")
        raise
    finally:
        if temp is not None and temp.exists():
            temp.unlink()


def load_board(root, now=None):
    """Validate snapshot against schema; stale snapshots are explicitly marked."""
    try:
        root = Path(root).resolve(strict=True)
        path = root / FILENAME
        if not path.is_file():
            return {}, "Worker board not yet connected; showing recorded review handoffs."
        if path.resolve().parent != root or path.stat().st_size > MAX_BYTES:
            raise ValueError("Unsafe board snapshot")
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(snapshot, dict) or snapshot.get("schema") != SCHEMA
                or snapshot.get("board") != "penny-business"):
            raise ValueError("Unknown board snapshot schema")
        observed = datetime.fromisoformat(snapshot["observed_at"])
        if observed.tzinfo is None:
            raise ValueError("Board timestamp must include timezone")
        tasks = normalize_tasks(snapshot["tasks"])
        age = (now or datetime.now(timezone.utc)) - observed
        if age < timedelta(seconds=-30) or age > timedelta(minutes=3):
            return tasks, "Worker board is stale; showing last reported task states."
        return tasks, "Worker board refreshed " + observed.strftime("%H:%M:%S UTC")
    except (OSError, ValueError, TypeError, KeyError):
        LOG.warning("Cannot load dashboard worker snapshot", exc_info=True)
        return {}, "Worker board unavailable; showing recorded review handoffs."


def status_label(status):
    return STATUS_NAMES.get(status, "Worker status: " + status)
