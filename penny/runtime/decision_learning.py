"""Convert a reconciled Penny decision into Research learning context.

No task transitions or archive writes here. A trusted Hermes/archive adapter
must supply an authenticated, applied receipt for the exact decision message
and the independently checked source proposal.
"""
from dataclasses import dataclass
import logging

from penny.qc.common import canonical_sha256, digest, exact_object, integer, text
from penny.runtime.proposal_handoff import FIELDS

logger = logging.getLogger(__name__)
DECISIONS = {"select": "selected", "reject": "rejected", "defer": "deferred"}
DETAIL_FIELDS = ("topic", "rationale", "next_research_question")


@dataclass(frozen=True)
class AppliedDecision:
    message_sha256: str
    proposal_id: str
    revision_sha256: str
    state: str
    applied_at: int


def decision_learning(message, detail, receipt, *, now):
    """Build one deterministic, private learning record from applied evidence.

    The detail digest is part of the exact applied message. The caller must
    reconcile persisted state, verify receipt provenance and archive this
    record idempotently; the returned dictionary is not a verified receipt.
    """
    try:
        if type(receipt) is not AppliedDecision:
            raise ValueError("Missing trusted applied decision receipt")
        exact_object(message, FIELDS, "proposal decision message")
        exact_object(detail, DETAIL_FIELDS, "decision detail")
        for key in ("message_id", "proposal_id", "task_id", "run_id", "authority_ref"):
            text(message[key], key, 160)
        for key in ("revision_sha256", "evidence_sha256"):
            digest(message[key], key)
        digest(receipt.message_sha256, "applied message")
        if (message["sender"], message["recipient"]) != ("penny", "research"):
            raise ValueError("Not a Penny-to-Research decision")
        if message["action"] not in DECISIONS or message["previous_revision_sha256"] is not None:
            raise ValueError("Invalid decision action or revision")
        if (receipt.proposal_id, receipt.revision_sha256, receipt.state) != (
                message["proposal_id"], message["revision_sha256"], DECISIONS[message["action"]]):
            raise ValueError("Applied receipt does not match decision")
        if canonical_sha256(message) != receipt.message_sha256:
            raise ValueError("Applied message digest mismatch")
        if canonical_sha256(detail) != message["evidence_sha256"]:
            raise ValueError("Decision rationale digest mismatch")
        text(detail["topic"], "authorized topic", 160)
        text(detail["rationale"], "decision rationale", 1200)
        question = detail["next_research_question"]
        if question is not None:
            text(question, "next research question", 500)
        integer(now, "current time")
        integer(receipt.applied_at, "applied time", now)

        lesson = "Decision: " + receipt.state + ". Reason: " + detail["rationale"]
        if question is not None:
            lesson += " Next research question: " + question
        text(lesson, "lesson", 2000)
        return {
            "record_id": "decision-" + receipt.message_sha256,
            "task_id": message["task_id"], "run_id": message["run_id"],
            "actor": "penny", "kind": "proposal_decision",
            "recorded_at": receipt.applied_at,
            "revision_sha256": receipt.revision_sha256,
            "evidence_sha256": receipt.message_sha256,
            "topic": detail["topic"], "lesson": lesson, "supersedes": None,
        }
    except Exception as exc:
        logger.warning("Decision learning rejected (%s)", type(exc).__name__)
        raise
