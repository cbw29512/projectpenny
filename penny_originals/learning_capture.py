"""Reconcile recorded owner decisions into the durable learning evidence store."""
import logging
from pathlib import Path

from penny_originals.learning_store import record_failure
from penny_originals.owner_review import load_package

LOG = logging.getLogger(__name__)


def capture_owner_feedback(queue_root):
    """Backfill the current regeneration request and preserve future owner rejections."""
    root = Path(queue_root).resolve(strict=True)
    count = 0
    for package in root.iterdir():
        if not package.is_dir() or package.is_symlink() or not (package / "review.json").is_file():
            continue
        try:
            manifest = package / "review.json"
            if manifest.is_symlink():
                raise ValueError("Unsafe review manifest")
            review = load_package(manifest)
            if review["job_id"] != package.name:
                raise ValueError("Review directory/job ID mismatch")
            if review["state"] not in ("CHANGES_REQUESTED", "DISAPPROVED", "REJECTED"):
                continue
            reason = review.get("owner_reason") or "Owner supplied no written reason."
            evidence = review["state"] + ": " + reason
            record_failure(root, review["job_id"], "owner_feedback", evidence)
            count += 1
        except (OSError, ValueError, TypeError, KeyError):
            LOG.exception("Cannot capture owner feedback from %s", package.name)
    return count
