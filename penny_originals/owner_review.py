"""Validated review-package records for Penny Command Center.

This module is intentionally independent of any HTTP framework.
"""
import logging
from pathlib import Path

from penny_originals.revision_contract import validate_revision, JOB_ID
from penny_originals.state_io import load_json_object

LOG = logging.getLogger(__name__)
SCHEMA = "penny.owner-review/v1"
STATES = frozenset({"AWAITING_OWNER", "CHANGES_REQUESTED", "REJECTED", "APPROVED", "DISAPPROVED"})


def validate_package(raw):
    """Fail closed on malformed or untrusted review metadata."""
    try:
        if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
            raise ValueError("Unsupported review package schema")
        if not isinstance(raw.get("job_id"), str) or not JOB_ID.fullmatch(raw["job_id"]):
            raise ValueError("Missing job ID")
        if not isinstance(raw.get("title"), str) or not raw["title"].strip():
            raise ValueError("Missing video title")
        if raw.get("state") not in STATES:
            raise ValueError("Invalid review state")
        for key in ("video", "contact_sheet", "captions", "technical_report"):
            value = raw.get(key)
            if not isinstance(value, str) or not value or Path(value).is_absolute():
                raise ValueError(f"{key} must be a relative package path")
            if (any(part in ("", ".", "..") or part.startswith(".") for part in Path(value).parts)
                    or Path(value).name in ("review.json", "regeneration-request.json", "decisions.jsonl")):
                raise ValueError(f"Unsafe package path: {key}")
        if len({raw[key] for key in ("video", "contact_sheet", "captions", "technical_report")}) != 4:
            raise ValueError("Review assets must be distinct")
        if raw.get("publication_authorized") is not False:
            raise ValueError("Review package must not authorize publication")
        if raw.get("owner_approved") is not (raw["state"] == "APPROVED"):
            raise ValueError("Owner approval and review state disagree")
        if "revision" in raw:
            validate_revision(raw["revision"], raw["job_id"])
        return raw
    except (TypeError, ValueError):
        LOG.exception("Review package refused")
        raise


def create_package(job_id, title, video, contact_sheet, captions, technical_report):
    """Construct a review record with no implied owner approval."""
    try:
        return validate_package({
            "schema": SCHEMA, "job_id": job_id, "title": title,
            "state": "AWAITING_OWNER", "owner_approved": False,
            "publication_authorized": False, "video": video,
            "contact_sheet": contact_sheet, "captions": captions,
            "technical_report": technical_report,
        })
    except (TypeError, ValueError):
        LOG.exception("Cannot create owner review package")
        raise


def load_package(path):
    """Load a bounded JSON record from an existing review directory."""
    try:
        return validate_package(load_json_object(path))
    except (OSError, ValueError, TypeError):
        LOG.exception("Cannot load review package %s", path)
        raise
