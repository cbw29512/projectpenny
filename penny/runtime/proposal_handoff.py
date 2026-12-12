"""Offline proposal handoff preflight; never authenticates or mutates Hermes.

The trusted adapter must supply the current task/run, authority, independent
evidence receipt, and reconciled replay record. Model text is never authority.
"""
from dataclasses import dataclass
import logging

from penny.qc.common import canonical_sha256, digest, exact_object, text

logger = logging.getLogger(__name__)

# A single proposal lifecycle, not a task queue or a second scheduler.
TRANSITIONS = {
    ("new", "submit"): ("research", "qc", "review"),
    ("review", "request_changes"): ("qc", "research", "correction"),
    ("correction", "revise"): ("research", "qc", "review"),
    ("review", "verify"): ("qc", "penny", "decision"),
    ("decision", "select"): ("penny", "research", "selected"),
    ("decision", "reject"): ("penny", "research", "rejected"),
    ("decision", "defer"): ("penny", "research", "deferred"),
}
FIELDS = ("message_id", "proposal_id", "task_id", "run_id", "sender",
          "recipient", "action", "revision_sha256", "previous_revision_sha256",
          "evidence_sha256", "authority_ref")


@dataclass(frozen=True)
class ProposalSnapshot:
    """Trusted, fenced view of existing Hermes/private archive records."""

    proposal_id: str
    state: str
    state_token: str
    revision_sha256: str | None
    task_id: str
    run_id: str
    authority_ref: str
    corrections_used: int
    correction_limit: int
    # Digest of the exact message whose findings/verdict the trusted runner checked.
    verified_qc_message_sha256: str | None = None
    # Only a reconciled applied receipt, looked up by message ID.
    applied_message_sha256: str | None = None
    # Only derived from the exact preceding Research handoff, never model input.
    prior_research_evidence_sha256: str | None = None


@dataclass(frozen=True)
class ProposalPlan:
    """Candidate transition; caller must fence and persist atomically."""

    state_token: str
    next_state: str
    revision_sha256: str
    message_sha256: str
    corrections_used: int
    action: str


def plan_proposal(snapshot, message, *, authenticated_role):
    """Reject forged roles, stale revisions, and unverified QC decisions."""
    try:
        if type(snapshot) is not ProposalSnapshot:
            raise ValueError("Missing trusted proposal snapshot")
        exact_object(message, FIELDS, "proposal message")
        for key in ("message_id", "proposal_id", "task_id", "run_id",
                    "sender", "recipient", "action", "authority_ref"):
            text(message[key], key, 160)
        for key in ("revision_sha256", "evidence_sha256"):
            digest(message[key], key)
        previous = message["previous_revision_sha256"]
        if previous is not None:
            digest(previous, "previous revision")
        text(snapshot.state_token, "state token", 160)
        if message["sender"] != authenticated_role or authenticated_role not in (
                "research", "qc", "penny"):
            raise ValueError("Unauthenticated sender role")
        if message["proposal_id"] != snapshot.proposal_id:
            raise ValueError("Wrong proposal")
        message_hash = canonical_sha256(message)
        revision = message["revision_sha256"]
        used, cap = snapshot.corrections_used, snapshot.correction_limit
        if type(used) is not int or type(cap) is not int or not 0 <= used <= cap:
            raise ValueError("Invalid correction budget")

        # Replays do not dispatch a task. Conflicting reuse of an ID fails closed.
        if snapshot.applied_message_sha256 is not None:
            digest(snapshot.applied_message_sha256, "applied receipt")
            if snapshot.applied_message_sha256 != message_hash:
                raise ValueError("Conflicting replay")
            # A historical receipt may be replayed after a later correction.
            # A no-op must describe current state, never the old message revision.
            if snapshot.state not in {route[2] for route in TRANSITIONS.values()}:
                raise ValueError("Applied receipt inconsistent with proposal state")
            current_revision = digest(snapshot.revision_sha256, "current revision")
            return ProposalPlan(snapshot.state_token, snapshot.state, current_revision,
                                message_hash, used, "noop")

        if (message["task_id"], message["run_id"], message["authority_ref"]) != (
                snapshot.task_id, snapshot.run_id, snapshot.authority_ref):
            raise ValueError("Stale task/run or invalid authority")
        route = TRANSITIONS.get((snapshot.state, message["action"]))
        if route is None or route[:2] != (authenticated_role, message["recipient"]):
            raise ValueError("Unauthorized proposal transition")

        # Only Research can replace a proposal, and it must cite the old revision.
        if snapshot.state == "new":
            if snapshot.revision_sha256 is not None or previous is not None:
                raise ValueError("Unexpected initial revision")
        else:
            digest(snapshot.revision_sha256, "current revision")
            if message["action"] == "revise":
                if previous != snapshot.revision_sha256:
                    raise ValueError("Stale correction")
                if revision == previous:
                    # A quote-only repair need not alter valid proposal text.
                    # Without proven previous evidence, unchanged text fails closed.
                    old_evidence = snapshot.prior_research_evidence_sha256
                    if (old_evidence is None or digest(old_evidence, "prior research evidence")
                            == message["evidence_sha256"]):
                        raise ValueError("Unchanged correction")
                if used >= cap:
                    raise ValueError("Correction budget exhausted")
                used += 1
            elif revision != snapshot.revision_sha256 or previous is not None:
                raise ValueError("Stale or unexpected revision")

        if authenticated_role == "qc":
            if snapshot.verified_qc_message_sha256 != message_hash:
                raise ValueError("Independent evidence receipt missing or mismatched")
            if message["action"] == "request_changes" and used >= cap:
                raise ValueError("Correction budget exhausted; reconcile blocker")

        return ProposalPlan(snapshot.state_token, route[2], revision,
                            message_hash, used, "prepare_transition")
    except Exception as exc:
        logger.warning("Proposal preflight rejected (%s)", type(exc).__name__)
        raise
