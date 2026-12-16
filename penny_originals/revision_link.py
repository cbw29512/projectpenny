"""Verify a regeneration submission and reconcile its explicit receipt."""
import hashlib
import json
import logging
from pathlib import Path

from penny_originals.owner_review import load_package
from penny_originals.revision_contract import SCHEMA, JOB_ID, TASK_ID, validate_revision

LOG = logging.getLogger(__name__)


def request_for(root, parent_id):
    """Only a durable dispatched request can authorize replacement lineage."""
    if not isinstance(parent_id, str) or not JOB_ID.fullmatch(parent_id):
        raise ValueError("Invalid revision parent job")
    root = Path(root).resolve(strict=True)
    package = root / parent_id
    if package.is_symlink() or not package.is_dir():
        raise ValueError("Unavailable original review package")
    manifest = package / "review.json"
    path = package / "regeneration-request.json"
    if manifest.is_symlink() or path.is_symlink() or path.stat().st_size > 65536:
        raise ValueError("Unsafe regeneration metadata")
    parent = load_package(manifest)
    request = json.loads(path.read_text(encoding="utf-8"))
    if (parent["job_id"] != parent_id or parent["state"] != "CHANGES_REQUESTED"
            or not isinstance(request, dict) or request.get("schema") != "penny.regeneration-request/v1"
            or request.get("job_id") != parent_id or request.get("status") != "DISPATCHED"
            or request.get("source_video") != parent["video"]):
        raise ValueError("No corresponding dispatched regeneration request")
    return package, parent, request


def file_hash(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def asset(root, name):
    path = (root / name).resolve(strict=True)
    if root not in path.parents or not path.is_file():
        raise ValueError("Revision asset outside parent package")
    return path


def make_revision(root, parent_id, child_id, task_id, video, captions):
    """Bind validated media to the exact owner request and actual task."""
    try:
        if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
            raise ValueError("A real dispatched Hermes task ID is required")
        package, parent, request = request_for(root, parent_id)
        original = file_hash(asset(package, parent["video"]))
        if task_id != request.get("task_id") or original != request.get("source_video_sha256"):
            raise ValueError("Revision task ID or immutable source digest does not match")
        new_video = file_hash(Path(video))
        new_captions = file_hash(Path(captions))
        if new_video == original and new_captions == file_hash(asset(package, parent["captions"])):
            raise ValueError("Revision has identical video and captions; no changed output")
        return validate_revision({
            "schema": SCHEMA, "parent_job_id": parent_id, "task_id": task_id,
            "source_sha256": original, "replacement_video_sha256": new_video,
            "replacement_captions_sha256": new_captions,
        }, child_id)
    except (OSError, ValueError, TypeError, KeyError):
        LOG.exception("Revision submission refused")
        raise


def matching_replacements(root, records):
    """Reconcile only receipts matching the original request and prepared technical report."""
    matches = {}
    for review in records:
        if "revision" not in review:
            continue
        try:
            link = validate_revision(review["revision"], review["job_id"])
            _, _, request = request_for(root, link["parent_job_id"])
            if (link["task_id"] != request.get("task_id")
                    or link["source_sha256"] != request.get("source_video_sha256")):
                raise ValueError("Replacement link does not match original request")
            # A disapproved child retains the verified manifest as a tombstone.
            if review["state"] != "DISAPPROVED":
                child = Path(root).resolve(strict=True) / review["job_id"]
                for key in ("video", "captions", "contact_sheet"):
                    asset(child, review[key])
                report_path = asset(child, review["technical_report"])
                if report_path.stat().st_size > 65536:
                    raise ValueError("Unexpected technical report size")
                report = json.loads(report_path.read_text(encoding="utf-8"))
                if (not isinstance(report, dict) or report.get("schema") != "penny.review-technical-report/v1"
                        or report.get("review_copy_sha256") != link["replacement_video_sha256"]
                        or report.get("captions_sha256") != link["replacement_captions_sha256"]):
                    raise ValueError("Replacement report does not match receipt")
            matches.setdefault(link["parent_job_id"], []).append(review["job_id"])
        except (OSError, ValueError, TypeError, KeyError):
            LOG.warning("Unable to verify replacement receipt for %s", review["job_id"], exc_info=True)
    return {key: sorted(value) for key, value in matches.items()}
