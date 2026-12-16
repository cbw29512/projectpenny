"""Resume only owner-authorized deletion of isolated generated review assets."""
import logging
from pathlib import Path

from penny_originals.state_io import atomic_json

LOG = logging.getLogger(__name__)
ASSETS = ("video", "contact_sheet", "captions", "technical_report")


def asset_path(root, relative, require_exists=True):
    """Reject symlinks and paths escaping the package, including indirect symlinks."""
    base = Path(root).resolve(strict=True)
    candidate = base / relative
    path = candidate.resolve(strict=require_exists)
    if (base not in path.parents or path != candidate or candidate.is_symlink()
            or (path.exists() and not path.is_file())):
        raise ValueError("Refusing to modify a path outside the isolated review assets")
    return path


def targets_for(root, record):
    paths = {key: asset_path(root, record[key], require_exists=False) for key in ASSETS}
    if len(set(paths.values())) != len(ASSETS):
        raise ValueError("Review asset names must be distinct")
    return paths


def cleanup_outputs(root, record):
    """Tombstone must already exist before cleanup. Retain honest per-file outcome."""
    if record["state"] != "DISAPPROVED" or record.get("cleanup_status") not in ("PENDING", "PARTIAL"):
        return record
    try:
        paths = targets_for(root, record)
        removed = []
        for key, target in paths.items():
            try:
                target.unlink(missing_ok=True)
                removed.append(key)
            except OSError:
                LOG.exception("Owner-authorized cleanup failed for %s/%s", Path(root).name, key)
        record["deleted_assets"] = removed
        record["cleanup_status"] = "COMPLETE" if len(removed) == len(ASSETS) else "PARTIAL"
        atomic_json(Path(root) / "review.json", record)
        return record
    except (OSError, ValueError, TypeError):
        LOG.exception("Cannot reconcile closed review cleanup %s", Path(root).name)
        raise
