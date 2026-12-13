"""Verify the exact persisted P01 execution evidence before verdict assembly."""
from hashlib import sha256
import logging

from .common import canonical_bytes, canonical_sha256
from .ollama_transport import strict_json
from .private_record import read_private_record

logger = logging.getLogger(__name__)


def verify_check_log(log_root, record, report, request, *, reviewer_run_id, limits):
    try:
        raw = read_private_record(log_root, record["log_sha256"], max_bytes=limits.max_payload_bytes)
        log = strict_json(raw)
        if (sha256(raw).hexdigest() != record["log_sha256"] or canonical_bytes(log) != raw
                or log["request_sha256"] != canonical_sha256(request)
                or log["reviewer_run_id"] != reviewer_run_id or log["report"] != report
                or log["report"]["status"] != record["status"]
                or any(log[k] != record[k] for k in ("review_id", "task_id", "revision",
                    "manifest_sha256", "check_id", "finished_at"))):
            raise ValueError("Independent P01 execution log does not reconcile")
        return True
    except Exception as exc:
        logger.warning("P01 execution log verification refused (%s)", type(exc).__name__)
        raise
