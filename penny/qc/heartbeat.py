"""Strict heartbeat validation for the real NucBox QC worker."""
import logging
from .common import ValidationLimits, digest, exact_object, integer, text, uuid_text

logger = logging.getLogger(__name__)


def validate_heartbeat(payload, *, limits, now):
    try:
        if not isinstance(limits, ValidationLimits):
            raise ValueError("Explicit measured QC limits are required")
        integer(now, "current time")
        row = exact_object(payload, ("schema", "worker_id", "status", "checked_at", "model",
            "model_digest", "queue_depth", "current_review_id", "last_success_at", "last_error_code"),
            "QC heartbeat")
        if row["schema"] != "penny-qc-worker/v1" or row["worker_id"] != "nucbox-qc":
            raise ValueError("Unexpected QC heartbeat identity")
        if row["status"] not in ("ready", "running", "failed"):
            raise ValueError("Invalid QC worker status")
        if integer(row["checked_at"], "heartbeat timestamp") > now:
            raise ValueError("Heartbeat timestamp is in the future")
        integer(row["queue_depth"], "QC queue depth", limits.max_queue_depth)
        if row["model"] is None and row["model_digest"] is None:
            if row["status"] != "failed":
                raise ValueError("Healthy worker must identify its model")
        else:
            text(row["model"], "model identifier", limits.max_text_chars)
            digest(row["model_digest"], "model digest")
        if row["current_review_id"] is not None:
            uuid_text(row["current_review_id"], "current review ID")
        if row["status"] == "running" and row["current_review_id"] is None:
            raise ValueError("Running worker must identify its review")
        if row["status"] == "ready" and row["current_review_id"] is not None:
            raise ValueError("Ready worker cannot own an active review")
        if row["last_success_at"] is not None:
            last_success = integer(row["last_success_at"], "last success timestamp")
            if last_success > now or last_success > row["checked_at"]:
                raise ValueError("Last success timestamp is after the heartbeat")
        if row["last_error_code"] is not None:
            text(row["last_error_code"], "worker error code", 64, r"[a-z0-9][a-z0-9_.-]{0,63}")
        if row["status"] == "failed" and row["last_error_code"] is None:
            raise ValueError("Failed worker must expose an error code")
        return row
    except Exception as exc:
        logger.warning("QC heartbeat rejected (%s)", type(exc).__name__)
        raise
