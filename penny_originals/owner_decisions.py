"""Serialized owner decisions with durable regeneration intent and honest cleanup."""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from penny_originals.owner_review import load_package, validate_package
from penny_originals.owner_cleanup import asset_path as _asset, cleanup_outputs, targets_for
from penny_originals.regeneration_intent import write_request, recover_intent
from penny_originals.state_io import atomic_json, package_lock

LOG = logging.getLogger(__name__)
CLOSED = frozenset(("APPROVED", "DISAPPROVED", "CHANGES_REQUESTED", "REJECTED"))


def _audit(root, event):
    """A durable decision is authoritative even if the secondary audit append fails."""
    try:
        path = Path(root) / "decisions.jsonl"
        if path.is_symlink():
            raise ValueError("Unsafe decision audit file")
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, sort_keys=True) + "\n")
    except (OSError, ValueError):
        LOG.exception("Decision saved; secondary audit append failed")


def recover_package(root):
    """Reconcile an interrupted authorized decision while holding its package lock."""
    try:
        with package_lock(root):
            record = load_package(Path(root) / "review.json")
            if recover_intent(root, record):
                _audit(root, {"job_id": record["job_id"], "action": "regenerate",
                              "reason": record["owner_reason"], "at": record["owner_decision_at"]})
            if record["state"] == "DISAPPROVED":
                cleanup_outputs(root, record)
            return record
    except (OSError, ValueError, TypeError):
        LOG.exception("Cannot recover review state")
        raise


def decide(root, action, reason=""):
    """Exactly one owner decision may close a review; other concurrent actions fail."""
    try:
        root = Path(root).resolve(strict=True)
        with package_lock(root):
            record = load_package(root / "review.json")
            if recover_intent(root, record):
                _audit(root, {"job_id": record["job_id"], "action": "regenerate",
                              "reason": record["owner_reason"], "at": record["owner_decision_at"]})
            if record["state"] in CLOSED:
                raise ValueError("This review is already closed")
            now = datetime.now(timezone.utc).isoformat()
            if action == "approve":
                record.update(state="APPROVED", owner_approved=True, owner_reason="")
            elif action == "regenerate":
                if not isinstance(reason, str) or len(reason.strip()) < 5:
                    raise ValueError("A specific regeneration reason (at least 5 characters) is required")
                record.update(state="CHANGES_REQUESTED", owner_approved=False,
                              owner_reason=reason.strip()[:2000])
                write_request(root, record, record["owner_reason"], now)
            elif action == "disapprove":
                if not isinstance(reason, str):
                    raise ValueError("Disapproval note must be text")
                targets_for(root, record)
                record.update(state="DISAPPROVED", owner_approved=False,
                              owner_reason=reason.strip()[:2000], deleted_assets=[],
                              cleanup_status="PENDING")
            else:
                raise ValueError("Unknown owner decision")
            record.update(owner_decision_at=now, publication_authorized=False)
            validate_package(record)
            # The tombstone is always committed before deleting generated review media.
            atomic_json(root / "review.json", record)
            if action == "disapprove":
                try:
                    cleanup_outputs(root, record)
                except (OSError, ValueError, TypeError):
                    LOG.warning("Disapproval saved; cleanup remains pending for next maintenance pass")
            _audit(root, {"job_id": record["job_id"], "action": action,
                          "reason": record["owner_reason"], "at": now})
            return record
    except (OSError, ValueError, TypeError):
        LOG.exception("Owner decision failed: %s", action)
        raise
