"""Persist and recover decision feedback using the existing private archive.

Only the trusted handoff adapter may supply a reconciled AppliedDecision.
This is an evidence sink, not a scheduler, receipt issuer or role authenticator.
No directory scan or model-selected archive key is an authority to read.
"""
from dataclasses import asdict
import logging

from penny.qc.common import canonical_bytes, canonical_sha256, exact_object, digest
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import persist_private_record, read_private_record
from penny.runtime.company_knowledge import validated_learning, relevant_lessons
from penny.runtime.decision_learning import AppliedDecision, decision_learning

logger = logging.getLogger(__name__)
SCHEMA = "penny.decision-learning/v1"
MAX_RECORD_BYTES = 32 * 1024


def _envelope(message, detail, receipt, *, now):
    # Derive the lesson from the exact applied message and rationale, never
    # accept a model-supplied learning row or a free-form approval.
    lesson = decision_learning(message, detail, receipt, now=now)
    return {"schema": SCHEMA, "message": message, "detail": detail,
            "receipt": asdict(receipt), "lesson": lesson}


def persist_decision(root, message, detail, receipt, *, now):
    """Record feedback once, keyed by its already-applied message digest.

    The caller authenticates and reconciles native application before entry.
    Replaying the same evidence is idempotent; conflicting content or time
    for the same decision is refused by the existing immutable record store.
    """
    try:
        row = _envelope(message, detail, receipt, now=now)
        raw = canonical_bytes(row)
        if len(raw) > MAX_RECORD_BYTES:
            raise ValueError("Decision feedback exceeds archive bound")
        key = receipt.message_sha256
        persist_private_record(root, key, raw)
        return key
    except Exception as exc:
        logger.warning("Decision feedback persistence refused (%s)", type(exc).__name__)
        raise


def load_decision(root, receipt, *, now):
    """Recover feedback for a trusted, independently reconciled receipt.

    Validate exact bytes, original rationale, full receipt and derived
    lesson again. An archived envelope alone is not proof of native application.
    """
    try:
        if type(receipt) is not AppliedDecision:
            raise ValueError("Missing reconciled decision receipt")
        key = digest(receipt.message_sha256, "applied message")
        raw = read_private_record(root, key, max_bytes=MAX_RECORD_BYTES)
        row = exact_object(strict_json(raw),
            ("schema", "message", "detail", "receipt", "lesson"), "decision envelope")
        if row["schema"] != SCHEMA or canonical_bytes(row) != raw:
            raise ValueError("Noncanonical decision envelope")
        expected = _envelope(row["message"], row["detail"], receipt, now=now)
        if row != expected:
            raise ValueError("Decision archive differs from reconciled receipt")
        return expected["lesson"]
    except Exception as exc:
        logger.warning("Decision feedback recovery refused (%s)", type(exc).__name__)
        raise


def decision_context(root, receipts, *, authenticated_role, allowed_topics,
                     now, max_records, limit):
    """Project a bounded, owner-authorized slice of durable decision feedback.

    The trusted caller selects reconciled native receipts and topic scope.
    QC receives no decision content, even when a caller supplies its keys.
    Missing or conflicting authorized records fail closed instead of silently
    teaching from an incomplete slice.
    """
    try:
        from penny.qc.common import integer
        integer(max_records, "decision record limit")
        integer(limit, "lesson limit")
        if authenticated_role not in ("research", "penny", "qc"):
            raise ValueError("Unknown authenticated learning role")
        if type(allowed_topics) not in (set, frozenset):
            raise ValueError("Missing authorized topic scope")
        if authenticated_role == "qc":
            return ()
        if type(receipts) not in (list, tuple) or len(receipts) > max_records:
            raise ValueError("Invalid or oversized decision receipt slice")
        rows = [load_decision(root, receipt, now=now) for receipt in receipts]
        # Each row was reconstructed from a trusted reconciled receipt above.
        validated = validated_learning(rows,
            verified_record_digests={canonical_sha256(row) for row in rows},
            now=now, max_records=max_records)
        return relevant_lessons(validated, role=authenticated_role,
            allowed_topics=allowed_topics, limit=limit)
    except Exception as exc:
        logger.warning("Decision context refused (%s)", type(exc).__name__)
        raise
