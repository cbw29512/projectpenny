"""Private immutable proposal evidence, using the existing record archive."""
import base64
from hashlib import sha256
import logging

from penny.qc.common import canonical_bytes, canonical_sha256, digest, exact_object
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import persist_private_record, read_private_record
from penny.runtime.proposal_qc_receipt import MAX_EVIDENCE_BYTES

logger = logging.getLogger(__name__)
SCHEMA = "penny.proposal-evidence/v1"
MAX_RECORD = 4 * 1024 * 1024
KINDS = frozenset(("revision", "research-evidence", "qc-evidence"))


def record_key(lane, kind, expected):
    if kind not in KINDS:
        raise ValueError("Unknown proposal evidence kind")
    digest(expected, "proposal evidence digest")
    # Content-addressed within the approved proposal, not globally accessible.
    return canonical_sha256({"schema":SCHEMA, "board":lane.board,
        "task":lane.task_id, "proposal":lane.proposal_id,
        "authority":lane.authority_ref, "kind":kind, "sha256":expected})


def _checked(raw, expected):
    if (type(raw) is not bytes or not 0 < len(raw) <= MAX_EVIDENCE_BYTES
            or sha256(raw).hexdigest() != expected):
        raise ValueError("Proposal evidence bytes differ")
    return raw


def archive_evidence(root, lane, kind, expected, raw):
    try:
        key = record_key(lane, kind, expected)
        _checked(raw, expected)
        row = {"schema":SCHEMA, "key":key,
               "payload":base64.b64encode(raw).decode("ascii")}
        return persist_private_record(root, key, canonical_bytes(row))
    except Exception as exc:
        logger.warning("Proposal evidence archive refused (%s)", type(exc).__name__)
        raise


def load_evidence(root, lane, kind, expected):
    try:
        key = record_key(lane, kind, expected)
        raw = read_private_record(root,key,max_bytes=MAX_RECORD)
        row = exact_object(strict_json(raw), ("schema","key","payload"),
                           "proposal evidence")
        if (row["schema"] != SCHEMA or row["key"] != key
                or canonical_bytes(row) != raw or type(row["payload"]) is not str):
            raise ValueError("Invalid private proposal evidence")
        return _checked(base64.b64decode(row["payload"], validate=True), expected)
    except Exception as exc:
        logger.warning("Proposal evidence read refused (%s)", type(exc).__name__)
        raise
