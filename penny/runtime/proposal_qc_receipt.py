"""Authenticated, bounded QC handoff envelope for trusted service code only.

HMAC authenticates possession of the provisioned QC-lane secret, not the
truth of model output. The independent checker must establish its verdict
before issuing a receipt. Neither key nor issuer belongs in model tools.
"""
from hashlib import sha256
from hmac import compare_digest, digest as mac
import logging

from penny.qc.common import canonical_bytes, canonical_sha256, digest, exact_object, integer
from penny.runtime.proposal_handoff import FIELDS

logger = logging.getLogger(__name__)
SCHEMA = "penny.proposal-qc-receipt/v1"
MAX_EVIDENCE_BYTES = 2 * 1024 * 1024
BODY_FIELDS = ("schema", "board", "profile", "message_sha256", "issued_at")


def _body(lane, message, evidence, issued_at):
    # Bind the complete message (including revision, task, run, action,
    # authority and evidence digest), not just a claimed verdict string.
    exact_object(message, FIELDS, "QC message")
    routes = {"verify": "penny", "request_changes": "research"}
    if (message["sender"] != "qc" or message["action"] not in routes
            or message["recipient"] != routes[message["action"]]
            or message["previous_revision_sha256"] is not None
            or (message["task_id"], message["proposal_id"], message["authority_ref"]) !=
               (lane.task_id, lane.proposal_id, lane.authority_ref)):
        raise ValueError("QC receipt lane or route mismatch")
    if (type(evidence) is not bytes or not 0 < len(evidence) <= MAX_EVIDENCE_BYTES
            or sha256(evidence).hexdigest() != digest(message["evidence_sha256"], "evidence digest")):
        raise ValueError("QC receipt evidence bytes differ")
    integer(issued_at, "QC receipt issue time")
    return {"schema": SCHEMA, "board": lane.board, "profile": lane.qc_profile,
            "message_sha256": canonical_sha256(message), "issued_at": issued_at}


def _tag(body, key):
    # A dedicated 256-bit random secret must be provisioned out of band.
    if type(key) is not bytes or len(key) != 32:
        raise ValueError("Invalid QC receipt key")
    return mac(key, canonical_bytes(body), "sha256").hex()


def issue_qc_receipt(lane, message, evidence, *, key, now):
    """Only the trusted independent QC service may issue after verification."""
    try:
        body = _body(lane, message, evidence, now)
        return {**body, "tag": _tag(body, key)}
    except Exception as exc:
        logger.warning("QC receipt issuance refused (%s)", type(exc).__name__)
        raise


def verify_qc_receipt(lane, message, evidence, receipt, *, key, now, max_age):
    """Return the planner's exact verified-message digest, or fail closed."""
    try:
        exact_object(receipt, (*BODY_FIELDS, "tag"), "QC receipt")
        integer(now, "receipt verification time")
        if type(max_age) is not int or not 1 <= max_age <= 3600:
            raise ValueError("Invalid QC receipt freshness policy")
        issued = integer(receipt["issued_at"], "QC receipt issue time")
        if not 0 <= now - issued <= max_age:
            raise ValueError("Stale or future QC receipt")
        body = _body(lane, message, evidence, issued)
        supplied = {field: receipt[field] for field in BODY_FIELDS}
        if canonical_bytes(supplied) != canonical_bytes(body):
            raise ValueError("QC receipt message or lane differs")
        tag = digest(receipt["tag"], "QC receipt tag")
        if not compare_digest(tag, _tag(body, key)):
            raise ValueError("QC receipt authentication failed")
        return body["message_sha256"]
    except Exception as exc:
        logger.warning("QC receipt rejected (%s)", type(exc).__name__)
        raise
