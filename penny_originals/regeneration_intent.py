"""Persist and recover an owner-requested regeneration intent."""
import logging
from datetime import datetime
from pathlib import Path

from penny_originals.owner_cleanup import asset_path
from penny_originals.state_io import atomic_json, file_digest, load_json_object

LOG = logging.getLogger(__name__)
REQUEST_SCHEMA = "penny.regeneration-request/v1"


def write_request(root, record, reason, requested_at):
    target = Path(root) / "regeneration-request.json"
    if target.exists() or target.is_symlink():
        raise ValueError("A regeneration request already exists for this review")
    video = asset_path(root, record["video"])
    request = {
        "schema": REQUEST_SCHEMA, "job_id": record["job_id"], "status": "QUEUED",
        "reason": reason, "requested_at": requested_at, "source_video": record["video"],
        "source_video_sha256": file_digest(video), "attempts": 0,
    }
    atomic_json(target, request)
    return request


def recover_intent(root, record):
    """Resume a committed request if a crash occurred before saving its review state."""
    path = Path(root) / "regeneration-request.json"
    if record["state"] != "AWAITING_OWNER" or not path.exists():
        return False
    try:
        request = load_json_object(path)
        reason = request.get("reason")
        timestamp = request.get("requested_at")
        if (request.get("schema") != REQUEST_SCHEMA or request.get("job_id") != record["job_id"]
                or request.get("status") != "QUEUED" or request.get("source_video") != record["video"]
                or not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 2000
                or not isinstance(timestamp, str) or datetime.fromisoformat(timestamp).tzinfo is None):
            raise ValueError("Incomplete regeneration intent")
        if file_digest(asset_path(root, record["video"])) != request.get("source_video_sha256"):
            raise ValueError("Original changed after regeneration intent")
        record.update(state="CHANGES_REQUESTED", owner_reason=reason,
                      owner_decision_at=timestamp, owner_approved=False,
                      publication_authorized=False)
        atomic_json(Path(root) / "review.json", record)
        LOG.info("Recovered committed owner regeneration for %s", record["job_id"])
        return True
    except (OSError, ValueError, TypeError):
        LOG.exception("Cannot recover regeneration intent")
        raise
