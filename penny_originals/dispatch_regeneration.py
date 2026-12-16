"""Dispatch owner-requested regenerations into Penny's existing Hermes Kanban worker."""
import hashlib
import json
import logging
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from penny_originals.owner_decisions import _asset, recover_package
from penny_originals.owner_review import load_package
from penny_originals.production_task import build_regeneration_body
from penny_originals.state_io import atomic_json, file_digest, load_json_object, package_lock, worker_environment
from penny_originals.learning_store import record_failure

LOG = logging.getLogger(__name__)
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def load_request(package):
    """Validate request, owner decision, immutable source and idempotency key."""
    try:
        root = Path(package).resolve(strict=True)
        review = load_package(root / "review.json")
        if review["state"] == "AWAITING_OWNER":
            review = recover_package(root)
        request_path = root / "regeneration-request.json"
        request = load_json_object(request_path)
        if not JOB_ID.fullmatch(str(review.get("job_id", ""))):
            raise ValueError("Invalid review job ID")
        if request.get("schema") != "penny.regeneration-request/v1":
            raise ValueError("Unsupported regeneration request schema")
        if request.get("job_id") != review["job_id"]:
            raise ValueError("Review and regeneration job IDs disagree")
        if review.get("state") != "CHANGES_REQUESTED":
            raise ValueError("Review is not in changes-requested state")
        if review.get("owner_approved") is not False or review.get("publication_authorized") is not False:
            raise ValueError("Regeneration request cannot carry approval or publication authority")
        if request.get("status") in ("DISPATCHED", "DISPATCH_FAILED"):
            return root, review, request, request_path, None
        if request.get("status") != "QUEUED":
            raise ValueError("Unknown regeneration request status")
        reason = request.get("reason")
        if not isinstance(reason, str) or len(reason.strip()) < 5 or reason != review.get("owner_reason"):
            raise ValueError("Regeneration reason is missing or too short")
        if request.get("source_video") != review.get("video"):
            raise ValueError("Regeneration source does not match the reviewed video")
        video = _asset(root, review["video"])
        actual = file_digest(video)
        if actual != request.get("source_video_sha256"):
            raise ValueError("Source video changed after owner requested regeneration")
        key_material = (review["job_id"] + ":" + actual + ":" + reason.strip()).encode("utf-8")
        idempotency_key = "penny-review-" + hashlib.sha256(key_material).hexdigest()
        return root, review, request, request_path, {
            "video": video, "video_sha256": actual,
            "reason": reason.strip(), "idempotency_key": idempotency_key,
        }
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        LOG.exception("Regeneration request refused: %s", package)
        raise


def dispatch(package, hermes_bin, profile="penny", board="penny-business",
             workspace=None, retry_failed=False):
    """Serialize manual and automatic dispatch; preserve a single idempotent task."""
    with package_lock(package, ".regeneration-dispatch.lock"):
        return _dispatch_locked(package, hermes_bin, profile, board, workspace, retry_failed)


def _dispatch_locked(package, hermes_bin, profile, board, workspace, retry_failed):
    try:
        root, review, request, request_path, validated = load_request(package)
        if validated is None and request.get("status") == "DISPATCH_FAILED" and retry_failed:
            request.update(status="QUEUED", dispatch_attempts=0)
            atomic_json(request_path, request)
            root, review, request, request_path, validated = load_request(package)
        if validated is None:
            return {"status": "ALREADY_DISPATCHED" if request.get("status") == "DISPATCHED" else request.get("status", "UNKNOWN"),
                    "task_id": request.get("task_id")}
        executable = hermes_bin or shutil.which("hermes")
        if not executable:
            raise FileNotFoundError("Hermes CLI not found; set --hermes-bin")
        deliverables = Path(workspace or Path.home() / "Penny" / "Deliverables").expanduser().resolve(strict=True)
        title = "Penny Originals regeneration: " + str(review.get("title", review["job_id"]))[:100]
        body = build_regeneration_body(root, review, validated)
        command = [
            str(executable), "-p", profile, "kanban", "--board", board, "create", title,
            "--body-file", "-", "--assignee", profile,
            "--workspace", "dir:" + str(deliverables),
            "--idempotency-key", validated["idempotency_key"],
            "--max-runtime", "2h", "--max-retries", "1",
            "--created-by", "penny-review", "--json",
        ]
        attempts = request.get("dispatch_attempts", 0)
        if type(attempts) is not int or not 0 <= attempts <= 3:
            raise ValueError("Invalid dispatch attempt count")
        if attempts == 3:
            request["status"] = "DISPATCH_FAILED"
            atomic_json(request_path, request)
            return {"status": "DISPATCH_FAILED", "task_id": None}
        request["dispatch_attempts"] = attempts + 1
        atomic_json(request_path, request)
        try:
            result = subprocess.run(command, input=body, text=True, capture_output=True,
                                    check=True, timeout=45, env=worker_environment())
            created = json.loads(result.stdout)
            task_id = created.get("id") if isinstance(created, dict) else None
            if not isinstance(task_id, str) or not re.fullmatch(r"t_[A-Za-z0-9]+", task_id):
                raise ValueError("Hermes did not return a valid task ID")
        except (OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
            request["last_dispatch_error"] = type(exc).__name__
            if request["dispatch_attempts"] >= 3:
                request["status"] = "DISPATCH_FAILED"
            atomic_json(request_path, request)
            try:
                record_failure(root.parent, review["job_id"], "dispatch_failure",
                               "Hermes task creation failed: " + type(exc).__name__)
            except (OSError, ValueError, TypeError):
                LOG.warning("Unable to record dispatch failure for learning")
            raise
        request["status"] = "DISPATCHED"
        request.pop("last_dispatch_error", None)
        request["task_id"] = task_id
        request["idempotency_key"] = validated["idempotency_key"]
        request["dispatched_at"] = datetime.now(timezone.utc).isoformat()
        atomic_json(request_path, request)
        LOG.info("Regeneration request dispatched to Penny task %s", task_id)
        return {"status": "DISPATCHED", "task_id": task_id}
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        LOG.exception("Could not dispatch owner-requested regeneration")
        raise


if __name__ == "__main__":
    from penny_originals.dispatch_cli import main
    main(dispatch)
