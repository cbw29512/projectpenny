"""Verify a regeneration submission and reconcile its explicit receipt."""
import logging
from pathlib import Path

from penny_originals.owner_review import load_package
from penny_originals.revision_contract import SCHEMA, JOB_ID, TASK_ID, validate_revision
from penny_originals.state_io import file_digest as file_hash, load_json_object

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
    request = load_json_object(path)
    if (parent["job_id"] != parent_id or parent["state"] != "CHANGES_REQUESTED"
            or not isinstance(request, dict) or request.get("schema") != "penny.regeneration-request/v1"
            or request.get("job_id") != parent_id or request.get("status") != "DISPATCHED"
            or request.get("source_video") != parent["video"]):
        raise ValueError("No corresponding dispatched regeneration request")
    return package, parent, request


def asset(root, name):
    path = (root / name).resolve(strict=True)
    if root not in path.parents or not path.is_file():
        raise ValueError("Revision asset outside parent package")
    return path


def make_revision(root, parent_id, child_id, task_id, video, captions, verified=None):
    """Bind validated media to the exact owner request and actual task."""
    try:
        if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
            raise ValueError("A real dispatched Hermes task ID is required")
        package, parent, request = request_for(root, parent_id)
        original = file_hash(asset(package, parent["video"]))
        if task_id != request.get("task_id") or original != request.get("source_video_sha256"):
            raise ValueError("Revision task ID or immutable source digest does not match")
        if verified is not None and (verified.video != Path(video) or verified.captions != Path(captions)):
            raise ValueError("Verified render paths do not match revision source")
        new_video = verified.video_sha256 if verified else file_hash(Path(video))
        new_captions = verified.captions_sha256 if verified else file_hash(Path(captions))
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
                report = load_json_object(report_path)
                if (not isinstance(report, dict) or report.get("schema") != "penny.review-technical-report/v1"
                        or report.get("review_copy_sha256") != link["replacement_video_sha256"]
                        or report.get("captions_sha256") != link["replacement_captions_sha256"]):
                    raise ValueError("Replacement report does not match receipt")
            matches.setdefault(link["parent_job_id"], []).append(review["job_id"])
        except (OSError, ValueError, TypeError, KeyError):
            LOG.warning("Unable to verify replacement receipt for %s", review["job_id"], exc_info=True)
    return {key: sorted(value) for key, value in matches.items()}
