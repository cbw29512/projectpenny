"""Pure recovery planning against a trusted Hermes task snapshot.

No shell execution, independent retry queue, or automatic policy changes.
The caller must authenticate the actor and apply the returned intention
using the current Hermes fence and approved recovery capability.
"""
from dataclasses import dataclass
import logging

from penny.qc.common import digest, integer, text

logger = logging.getLogger(__name__)
ROLES = ("research", "penny", "qc")
DEPENDENCIES = ("authorization", "owner_input", "owner_access", "owner_resource")


@dataclass(frozen=True)
class RecoverySnapshot:
    task_id: str
    run_id: str
    state_token: str
    role: str
    state: str
    failure_sha256: str
    attempts_used: int
    attempt_limit: int
    # Evidence of changed conditions, not merely a different model suggestion.
    last_attempt_condition_sha256: str | None


@dataclass(frozen=True)
class RecoveryEvidence:
    failure_sha256: str
    condition_sha256: str
    evidence_sha256: str
    # The trusted adapter, not the model, determines these capabilities.
    safe_repair_ref: str | None
    dependency_kind: str | None
    owner_action: str | None


@dataclass(frozen=True)
class RecoveryPlan:
    action: str
    state_token: str
    task_id: str
    run_id: str
    evidence_sha256: str
    repair_ref: str | None = None
    owner_action: str | None = None


def plan_recovery(snapshot, evidence, *, authenticated_role):
    """Prefer an authorized reversible repair; otherwise classify the dependency."""
    try:
        if type(snapshot) is not RecoverySnapshot or type(evidence) is not RecoveryEvidence:
            raise ValueError("Missing trusted recovery records")
        if snapshot.role not in ROLES or snapshot.role != authenticated_role:
            raise ValueError("Recovery principal does not own assignment")
        if snapshot.state not in ("running", "blocked"):
            raise ValueError("Task is not recoverable")
        for key in ("task_id", "run_id", "state_token"):
            text(getattr(snapshot, key), key, 160)
        for key in ("failure_sha256", "condition_sha256", "evidence_sha256"):
            digest(getattr(evidence, key), key)
        if snapshot.failure_sha256 != evidence.failure_sha256:
            raise ValueError("Stale failure evidence")
        used = integer(snapshot.attempts_used, "attempts used")
        cap = integer(snapshot.attempt_limit, "approved attempt limit")
        if used > cap:
            raise ValueError("Invalid attempt history")
        previous = snapshot.last_attempt_condition_sha256
        if previous is not None:
            digest(previous, "previous condition")
        if (used == 0) != (previous is None):
            raise ValueError("Missing or inconsistent retry history")
        if evidence.safe_repair_ref is not None:
            text(evidence.safe_repair_ref, "approved repair reference", 160)
        if evidence.dependency_kind not in (None, "ordinary_defect", "internal", *DEPENDENCIES):
            raise ValueError("Unknown dependency classification")
        if evidence.owner_action is not None:
            text(evidence.owner_action, "specific owner action", 300)
        if (evidence.dependency_kind in DEPENDENCIES) != (evidence.owner_action is not None):
            raise ValueError("Owner dependency and action must agree")

        args = (snapshot.state_token, snapshot.task_id, snapshot.run_id, evidence.evidence_sha256)
        if evidence.dependency_kind == "ordinary_defect":
            return RecoveryPlan("return_to_responsible_department", *args)
        if (evidence.safe_repair_ref is not None and used < cap
                and previous != evidence.condition_sha256):
            return RecoveryPlan("prepare_repair", *args, repair_ref=evidence.safe_repair_ref)
        if evidence.dependency_kind in DEPENDENCIES:
            # Never display an owner request until Hermes confirms a blocked task.
            action = "owner_dependency" if snapshot.state == "blocked" else "prepare_block"
            return RecoveryPlan(action, *args, owner_action=evidence.owner_action)
        return RecoveryPlan("internal_dependency", *args)
    except Exception as exc:
        logger.warning("Company recovery plan rejected (%s)", type(exc).__name__)
        raise
