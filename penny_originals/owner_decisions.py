"""Owner decisions and scoped cleanup for one isolated review package."""
import json
import logging
import os
from pathlib import Path
from datetime import datetime, timezone
from penny_originals.owner_review import load_package, validate_package

LOG = logging.getLogger(__name__)
ASSETS = ("video", "contact_sheet", "captions", "technical_report")


def _asset(root, relative):
    base = Path(root).resolve(strict=True)
    path = (base / relative).resolve(strict=True)
    if base not in path.parents or not path.is_file():
        raise ValueError("Refusing to modify a path outside this review package")
    return path


def _save(root, record):
    target = Path(root) / "review.json"
    temp = target.with_suffix(".json.tmp")
    try:
        temp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        os.replace(str(temp), str(target))
    except OSError:
        LOG.exception("Cannot persist owner decision")
        raise


def _audit(root, event):
    try:
        with (Path(root) / "decisions.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, sort_keys=True) + "\n")
    except OSError:
        LOG.exception("Cannot write decision audit")
        raise


def decide(root, action, reason=""):
    """Apply approve/regenerate/disapprove. Disapprove deletes derived review assets only."""
    try:
        record = load_package(Path(root) / "review.json")
        if record["state"] in ("APPROVED", "DISAPPROVED"):
            raise ValueError("This review is already closed")
        now = datetime.now(timezone.utc).isoformat()
        if action == "approve":
            record["state"] = "APPROVED"
            record["owner_approved"] = True
            record["owner_decision_at"] = now
            record["owner_reason"] = ""
        elif action == "regenerate":
            if not isinstance(reason, str) or len(reason.strip()) < 5:
                raise ValueError("A specific regeneration reason (at least 5 characters) is required")
            record["state"] = "CHANGES_REQUESTED"
            record["owner_approved"] = False
            record["owner_reason"] = reason.strip()[:2000]
            record["owner_decision_at"] = now
        elif action == "disapprove":
            if not isinstance(reason, str) or len(reason.strip()) < 5:
                raise ValueError("A disapproval reason (at least 5 characters) is required")
            targets = [_asset(root, record[key]) for key in ASSETS]
            record["state"] = "DISAPPROVED"
            record["owner_approved"] = False
            record["owner_reason"] = reason.strip()[:2000]
            record["owner_decision_at"] = now
            record["deleted_assets"] = list(ASSETS)
        else:
            raise ValueError("Unknown owner decision")
        record["publication_authorized"] = False
        validate_package(record)
        _save(root, record)
        if action == "disapprove":
            # Persist the tombstone first; a crash cannot leave an apparently
            # active review after some generated assets have been removed.
            for target in targets:
                target.unlink()
        _audit(root, {"job_id": record["job_id"], "action": action,
                      "reason": record.get("owner_reason", ""), "at": now})
        return record
    except (OSError, ValueError, TypeError):
        LOG.exception("Owner decision failed: %s", action)
        raise
