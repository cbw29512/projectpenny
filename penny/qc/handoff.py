"""Pure independent QC handoff planning; no scheduler or filesystem side effects."""
from dataclasses import dataclass
import json
import logging

from .common import canonical_bytes, canonical_sha256, digest, integer, text
from .review_gate import verify_review_gate

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReviewSnapshot:
    """Trusted adapter snapshot, never constructed from a model response.

    state_token must identify the exact current scheduler/lease state.
    request_sha256 binds the entire approved submission, including criteria.
    applied_result is a reconciled terminal receipt, not a pending intention.
    """
    request_sha256: str
    state_token: str
    state: str
    corrections_used: int
    correction_limit: int | None
    applied_result: str | None = None
    # Trusted deployment selection, not a reviewer-supplied claim. Legacy Mac
    # QC remains the default until the NucBox lane is explicitly qualified.
    expected_worker_id: str = "qc"


@dataclass(frozen=True)
class HandoffPlan:
    """A proposal only. Execution requires a fresh fenced comparison and receipt."""
    action: str
    task_id: str
    review_id: str
    revision: str
    manifest_sha256: str
    request_sha256: str
    state_token: str
    result_sha256: str
    finding_ids: tuple[str, ...]
    limitations: tuple[str, ...]
    reason: str


def plan_handoff(snapshot, result, request, *, evidence):
    """Reuse the full evidence gate; never trust a producer/model pass flag.

    The trusted caller supplies evidence, independent principal, approved
    worker settings and current task snapshot. This is NOT authentication,
    atomic scheduler mutation, a receipt store, or production authorization.
    """
    try:
        if type(snapshot) is not ReviewSnapshot:
            raise ValueError("Missing trusted scheduler snapshot")
        digest(snapshot.request_sha256, "current request digest")
        text(snapshot.state_token, "scheduler state token", 160)
        if snapshot.state not in ("review", "applied"):
            raise ValueError("Current task is not reviewable")
        used = integer(snapshot.corrections_used, "used correction count")
        cap = snapshot.correction_limit
        if cap is not None:
            integer(cap, "approved correction limit")
            if used > cap:
                raise ValueError("Correction history exceeds approved limit")
        if snapshot.applied_result is not None:
            digest(snapshot.applied_result, "applied result digest")
        if (snapshot.state == "applied") != (snapshot.applied_result is not None):
            raise ValueError("Inconsistent applied receipt")
        request = json.loads(canonical_bytes(request))
        result = json.loads(canonical_bytes(result))
        if canonical_sha256(request) != snapshot.request_sha256:
            raise ValueError("Stale or mismatched current submission")
        if snapshot.expected_worker_id not in ("qc", "nucbox-qc"):
            raise ValueError("Invalid trusted reviewer selection")
        if type(evidence) is not dict or "expected_worker_id" in evidence:
            raise ValueError("Invalid trusted evidence configuration")
        if verify_review_gate(result, request, expected_worker_id=snapshot.expected_worker_id,
                              **evidence) is not True:
            raise ValueError("Final evidence gate rejected result")

        # An applied receipt is authoritative only after recovery reconciliation.
        if snapshot.applied_result is not None:
            if snapshot.applied_result != result["result_sha256"]:
                raise ValueError("Conflicting result for already applied review")
            action, reason = "noop", "Exact review result already applied"
        elif result["verdict"] == "pass":
            action, reason = "prepare_promotion", "Verified result; artifact promotion still required"
        elif result["verdict"] == "blocked":
            action, reason = "block", "Review evidence or dependency unavailable"
        elif cap is None:
            action, reason = "block", "Approved correction budget missing"
        elif used >= cap:
            action, reason = "block", "Approved correction budget exhausted"
        else:
            action, reason = "request_changes", "Evidence-backed defect; return to producer"

        return HandoffPlan(
            action, request["task"]["task_id"], request["review_id"],
            request["submission"]["revision"], request["submission"]["manifest_sha256"],
            snapshot.request_sha256, snapshot.state_token, result["result_sha256"],
            tuple(row["id"] for row in result["findings"] if row["severity"] != "info"),
            tuple(result["limitations"]), reason)
    except Exception as exc:
        logger.warning("QC handoff planning rejected (%s)", type(exc).__name__)
        raise
