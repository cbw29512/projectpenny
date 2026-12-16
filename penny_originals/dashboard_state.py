"""Read-only dashboard projection of the durable owner-review queue."""
import logging
import re
from pathlib import Path

from penny_originals.owner_review import load_package
from penny_originals.dashboard_schema import Dashboard, DashboardItem
from penny_originals.dashboard_reconcile import reconcile
from penny_originals.state_io import load_json_object
from penny_originals.review_media import review_assets_available

LOG = logging.getLogger(__name__)
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
TASK_ID = re.compile(r"^t_[A-Za-z0-9]+$")
REQUEST_SCHEMA = "penny.regeneration-request/v1"


def read_regeneration(package, record):
    """Return recorded handoff state, never claim a worker is running from dispatch alone."""
    try:
        path = package / "regeneration-request.json"
        if path.resolve().parent != package or path.stat().st_size > 65536:
            raise ValueError("Unsafe regeneration record")
        request = load_json_object(path)
        if (not isinstance(request, dict)
                or request.get("schema") != REQUEST_SCHEMA
                or request.get("job_id") != record["job_id"]
                or request.get("source_video") != record["video"]
                or not isinstance(request.get("source_video_sha256"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", request["source_video_sha256"])):
            raise ValueError("Regeneration record does not match the review")
        status = request.get("status")
        if status == "QUEUED":
            return "Queued for Penny", ""
        if status == "DISPATCH_FAILED":
            return "Needs attention - dispatch failed after three attempts", ""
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
    records = []
    try:
        root = Path(root).resolve(strict=True)
        for directory in root.iterdir():
            if not directory.is_dir() or not (directory / "review.json").is_file():
                continue
            try:
                package = directory.resolve(strict=True)
                manifest = package / "review.json"
                if directory.is_symlink() or package.parent != root or manifest.resolve().parent != package:
                    raise ValueError("Review package escapes queue")
                record = load_package(manifest)
                job_id = record["job_id"]
                if not JOB_ID.fullmatch(job_id) or job_id != directory.name:
                    raise ValueError("Directory/job ID mismatch")
                records.append(record)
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
                    if review_assets_available(package, record):
                        item.status = "Ready for review"
                        result.review.append(item)
                    else:
                        item.status = "Needs attention - review assets missing or inaccessible"
                        result.attention.append(item)
                elif state == "CHANGES_REQUESTED":
                    item.status, item.task_id = read_regeneration(package, record)
                    result.working.append(item)
                else:
                    item.status = {
                        "APPROVED": "Approved - not published",
                        "DISAPPROVED": "Disapproved",
                        "REJECTED": "Rejected",
                    }[state]
                    if state == "DISAPPROVED" and record.get("cleanup_status") == "COMPLETE":
                        item.status = "Disapproved - outputs removed"
                    if state == "DISAPPROVED" and record.get("cleanup_status") in ("PENDING", "PARTIAL"):
                        item.status = "Disapproved - generated output cleanup pending"
                    result.finished.append(item)
            except (OSError, ValueError, TypeError, KeyError):
                LOG.exception("Skipping invalid dashboard package %s", directory.name)
                result.unreadable += 1
        return reconcile(root, result, records)
    except (OSError, ValueError, TypeError):
        LOG.exception("Unable to scan review queue")
        raise
