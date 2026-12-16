"""Dispatch owner-requested regenerations into Penny's existing Hermes Kanban worker."""
import argparse
import hashlib
import json
import logging
import os
import re
import shutil
import shlex
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from penny_originals.owner_decisions import _asset

LOG = logging.getLogger(__name__)
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def atomic_json(path, record):
    """Persist a request state update without exposing a partial JSON document."""
    target = Path(path)
    temp = target.with_name(target.name + ".tmp")
    try:
        temp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        os.replace(str(temp), str(target))
    except OSError:
        LOG.exception("Cannot persist regeneration dispatch state: %s", target)
        raise


def load_request(package):
    """Validate request, owner decision, immutable source and idempotency key."""
    try:
        root = Path(package).resolve(strict=True)
        review = json.loads((root / "review.json").read_text(encoding="utf-8"))
        request_path = root / "regeneration-request.json"
        request = json.loads(request_path.read_text(encoding="utf-8"))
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
        if request.get("status") != "QUEUED":
            return root, review, request, request_path, None
        reason = request.get("reason")
        if not isinstance(reason, str) or len(reason.strip()) < 5:
            raise ValueError("Regeneration reason is missing or too short")
        if request.get("source_video") != review.get("video"):
            raise ValueError("Regeneration source does not match the reviewed video")
        video = _asset(root, review["video"])
        digest = hashlib.sha256()
        with video.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        actual = digest.hexdigest()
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
             workspace=None):
    """Create one idempotent Hermes task; never invoke a renderer from the web server."""
    try:
        root, review, request, request_path, validated = load_request(package)
        if validated is None:
            return {"status": "ALREADY_DISPATCHED" if request.get("status") == "DISPATCHED" else request.get("status", "UNKNOWN"),
                    "task_id": request.get("task_id")}
        executable = hermes_bin or shutil.which("hermes")
        if not executable:
            raise FileNotFoundError("Hermes CLI not found; set --hermes-bin")
        deliverables = Path(workspace or Path.home() / "Penny" / "Deliverables").expanduser().resolve(strict=True)
        title = "Penny Originals regeneration: " + str(review.get("title", review["job_id"]))[:100]
        body = (
            "OWNER-REQUESTED REGENERATION.\n"
            "Use the existing Penny Originals creative-production workflow and its installed skills. "
            "Do not replace or bypass the existing renderer.\n\n"
            "OWNER'S EXACT REASON:\n" + validated["reason"] + "\n\n"
            "REVIEW PACKAGE: " + str(root) + "\n"
            "ORIGINAL VIDEO: " + str(validated["video"]) + "\n"
            "ORIGINAL VIDEO SHA-256: " + validated["video_sha256"] + "\n\n"
            "Create a new, uniquely named deliverable; preserve the original source and review package. "
            "Read the durable Penny learning records before beginning. Use /usr/bin/python3 -m "
            "penny_originals.learning_cli --queue-root " + shlex.quote(str(root.parent)) +
            " list from the project checkout. Apply relevant preventive checks to this job. "
            "For EVERY technical or creative-production failure record observed evidence with the learning_cli "
            "failure command (use --help); diagnose a root cause based on evidence, implement a reusable preventive check, "
            "apply it to the existing reusable workflow or checklist, verify it with real test evidence, and record the linked lesson via learning_cli lesson (use --help). "
            "Do not invent a diagnosis or claim owner approval. Preserve the owner's exact feedback. "
            "Address the owner's stated defect, then run the existing technical and caption validation. "
            "Report measured progress after completed production milestones or batches of frames/scenes. "
            "Use the actual Hermes task ID from your task context and never estimate counts or completion. "
            "From " + shlex.quote(str(Path(__file__).resolve().parent.parent)) +
            ", run /usr/bin/python3 -m penny_originals.production_progress --queue-root " +
            shlex.quote(str(root.parent)) +
            " --task-id YOUR_ACTUAL_TASK_ID --stage STAGE --completed COUNT --total TOTAL --unit UNIT --scope job. "
            "Define the job milestones before beginning and report completed verified milestones against that fixed total (unit milestones). For a stage-only measurement, change scope to stage and report actual batches/frames/scenes completed. "
            "100 percent of any reported units is not owner approval. "
            "Submit the new completed render to owner review with penny_originals.submit_render using "
            "--parent-job-id " + review["job_id"] + " --task-id YOUR_ACTUAL_TASK_ID in addition to the usual "
            "render-root, queue-root, new job-id and title. A completed task without a linked review submission "
            "is not a completed regeneration. "
            "Do not upload, publish, overwrite, or approve anything. The owner is the sole final reviewer.\n"
        )
        command = [
            str(executable), "-p", profile, "kanban", "--board", board, "create", title,
            "--body-file", "-", "--assignee", profile,
            "--workspace", "dir:" + str(deliverables),
            "--idempotency-key", validated["idempotency_key"],
            "--max-runtime", "2h", "--max-retries", "1",
            "--created-by", "penny-review", "--json",
        ]
        result = subprocess.run(command, input=body, text=True, capture_output=True,
                                check=True, timeout=45)
        created = json.loads(result.stdout)
        task_id = created.get("id") if isinstance(created, dict) else None
        if not isinstance(task_id, str) or not re.fullmatch(r"t_[A-Za-z0-9]+", task_id):
            raise ValueError("Hermes did not return a valid task ID; request remains retryable")
        request["status"] = "DISPATCHED"
        request["task_id"] = task_id
        request["idempotency_key"] = validated["idempotency_key"]
        request["dispatched_at"] = datetime.now(timezone.utc).isoformat()
        atomic_json(request_path, request)
        LOG.info("Regeneration request dispatched to Penny task %s", task_id)
        return {"status": "DISPATCHED", "task_id": task_id}
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        LOG.exception("Could not dispatch owner-requested regeneration")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--hermes-bin")
    parser.add_argument("--profile", default="penny")
    parser.add_argument("--board", default="penny-business")
    parser.add_argument("--workspace", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        print(json.dumps(dispatch(args.package, args.hermes_bin, args.profile,
                                  args.board, args.workspace), indent=2))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        LOG.exception("Penny regeneration dispatch failed")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
