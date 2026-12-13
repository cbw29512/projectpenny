"""Exact NAS delivery acknowledgement using the existing protected QC receipt root.

Only the authorized owner SSH delivery client may report its verified NAS
readback. The acknowledgement is not a QC verdict or native task transition.
"""
import logging
import re

from .common import canonical_bytes,canonical_sha256,digest,integer
from .private_record import persist_private_record

logger=logging.getLogger(__name__)
SCHEMA="penny.verified-nas-delivery/v1"


def from_export(row):
    """Derive a compact identity from the exact authenticated export."""
    try:
        task=row["task_id"]
        if row["schema"]!="penny.owner-good-export/v1" or not re.fullmatch(r"t_[a-f0-9]{8}",task):
            raise ValueError("Invalid accepted delivery identity")
        result={"schema":SCHEMA,"task_id":task,
                "review_run_id":integer(row["review_run_id"],"review run"),
                "request_sha256":digest(row["request_sha256"],"request"),
                "receipt_sha256":digest(row["receipt_sha256"],"review receipt"),
                "revision":digest(row["revision"],"revision")}
        if result["review_run_id"]<=0:
            raise ValueError("Missing review run")
        descriptors=[{k:f[k] for k in ("path","sha256","size_bytes")} for f in row["files"]]
        if not descriptors:
            raise ValueError("Missing delivered files")
        result["inventory_sha256"]=canonical_sha256(sorted(descriptors,key=lambda f:f["path"]))
        return result
    except Exception:
        logger.exception("Delivery receipt identity refused")
        raise


def delivery_key(ack):
    return canonical_sha256({"kind":SCHEMA,"task_id":ack["task_id"],
                            "request_sha256":ack["request_sha256"]})


def record(ack,accepted,receipt_root):
    """Re-derive expected identity from current independently accepted bytes."""
    try:
        expected=from_export(accepted)
        if canonical_bytes(ack)!=canonical_bytes(expected):
            raise ValueError("NAS acknowledgement differs from current accepted revision")
        key=delivery_key(expected)
        persist_private_record(receipt_root,key,canonical_bytes(expected))
        return {"schema":"penny.nas-delivery-recorded/v1","task_id":expected["task_id"],
                "delivery_sha256":canonical_sha256(expected)}
    except Exception:
        logger.exception("Delivery acknowledgement refused")
        raise
