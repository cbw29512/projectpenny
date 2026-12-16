"""Read-only dashboard projection of the durable owner-review queue."""
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from penny_originals.owner_review import load_package
from penny_originals.production_progress import read_progress
from penny_originals.dashboard_board import load_board, status_label, TERMINAL

LOG = logging.getLogger(__name__)
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
TASK_ID = re.compile(r"^t_[A-Za-z0-9]+$")
REQUEST_SCHEMA = "penny.regeneration-request/v1"


@dataclass
class DashboardItem:
    job_id: str
    title: str
    state: str
    status: str
    detail: str = ""
    task_id: str = ""
    thumbnail: str = ""
    updated_at: str = ""
    worker_status: str = ""
    progress: object = None


@dataclass
class Dashboard:
    review: list = field(default_factory=list)
    working: list = field(default_factory=list)
    finished: list = field(default_factory=list)
    unreadable: int = 0
    board_note: str = ""
    other: list = field(default_factory=list)


def read_regeneration(package, record):
    """Return recorded handoff state, never claim a worker is running from dispatch alone."""
    try:
        path = package / "regeneration-request.json"
        if path.resolve().parent != package or path.stat().st_size > 65536:
            raise ValueError("Unsafe regeneration record")
        request = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(request, dict)
                or request.get("schema") != REQUEST_SCHEMA
                or request.get("job_id") != record["job_id"]):
            raise ValueError("Regeneration record does not match the review")
        status = request.get("status")
        if status == "QUEUED":
            return "Queued for Penny", ""
        if status == "DISPATCHED":
            task_id = request.get("task_id", "")
            if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
                raise ValueError("Invalid dispatched task ID")
            return "Dispatched to Penny", task_id
        return "Worker status unavailable", ""
    except (OSError, ValueError, TypeError):
        LOG.warning("Cannot read regeneration state for %s", package.name, exc_info=True)
        return "Request recorded; status unavailable", ""


def load_dashboard(root):
    """Partition valid review packages; invalid records are counted, not shown as work."""
    result = Dashboard()
    try:
        root = Path(root).resolve(strict=True)
        for directory in root.iterdir():
            if not directory.is_dir() or not (directory / "review.json").is_file():
                continue
            try:
                package = directory.resolve(strict=True)
                manifest = package / "review.json"
                if package.parent != root or manifest.resolve().parent != package:
                    raise ValueError("Review package escapes queue")
                record = load_package(manifest)
                job_id = record["job_id"]
                if not JOB_ID.fullmatch(job_id) or job_id != directory.name:
                    raise ValueError("Directory/job ID mismatch")
                state = record["state"]
                reason = record.get("owner_reason", "")
                updated_at = record.get("owner_decision_at", "")
                detail = reason if isinstance(reason, str) else ""
                timestamp = updated_at if isinstance(updated_at, str) else ""
                item = DashboardItem(job_id, record["title"], state, "",
                                     detail=detail, updated_at=timestamp)
                if state in ("AWAITING_OWNER", "APPROVED"):
                    sheet = package / record["contact_sheet"]
                    if sheet.is_file() and package in sheet.resolve().parents:
                        item.thumbnail = record["contact_sheet"]
                if state == "AWAITING_OWNER":
                    item.status = "Ready for review"
                    result.review.append(item)
                elif state == "CHANGES_REQUESTED":
                    item.status, item.task_id = read_regeneration(package, record)
                    result.working.append(item)
                else:
                    item.status = {
                        "APPROVED": "Approved - not published",
                        "DISAPPROVED": "Disapproved - outputs removed",
                        "REJECTED": "Rejected",
                    }[state]
                    result.finished.append(item)
            except (OSError, ValueError, TypeError, KeyError):
                LOG.exception("Skipping invalid dashboard package %s", directory.name)
                result.unreadable += 1
        # Merge by the actual Hermes task ID, not by titles or guesses.
        tasks, result.board_note = load_board(root)
        pending = []
        for item in result.working:
            task = tasks.pop(item.task_id, None)
            if task:
                item.status = status_label(task["status"])
                item.worker_status = task["status"]
                if task["status"] in TERMINAL:
                    item.status += " (revision submission not verified)"
                    result.finished.append(item)
                    continue
            pending.append(item)
        result.working = pending
        for task in tasks.values():
            state = task["status"]
            item = DashboardItem("", task["title"], "TASK_" + state.upper(), status_label(state),
                                 detail="Assigned to " + task["assignee"] if task["assignee"] else "Unassigned",
                                 task_id=task["id"], worker_status=state)
            # Unlinked historical board items must not inflate the production queue.
            # Only explicitly named Penny Originals production jobs are in scope.
            if task["title"].casefold().startswith(("penny originals production:", "penny originals regeneration:")):
                (result.finished if state in TERMINAL else result.working).append(item)
            else:
                result.other.append(item)
        for item in result.working:
            if not result.board_note.startswith("Worker board refreshed "):
                item.worker_status = "unknown"
            item.progress = read_progress(root, item.task_id)
        # Stable ordering makes a manual refresh predictable.
        for items in (result.review, result.working, result.finished, result.other):
            items.sort(key=lambda item: (item.updated_at, item.job_id), reverse=True)
        return result
    except (OSError, ValueError, TypeError):
        LOG.exception("Unable to scan review queue")
        raise
