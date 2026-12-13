"""Read and apply the current native review using the private submission archive."""
import logging

from . import hermes_review
from .common import digest
from .hermes_submission import NativeSubmissionLane
from .submission_archive import load_submission

logger = logging.getLogger(__name__)


def load_native_review(conn, task_id, *, submission_lane, review_lane,
                       reviewer_run_id, limits, now):
    """Trusted scheduler-side intake; never accept a model-selected archive key.

    Runtime must authenticate the active reviewer, pin the native board
    connection and provide owner-provisioned lanes. This does not authenticate
    a remote worker, start inference, or mutate scheduler state.
    """
    try:
        lane = submission_lane
        if (type(lane) is not NativeSubmissionLane
                or type(review_lane) is not hermes_review.NativeReviewLane
                or lane.board != "penny-business" or review_lane.board != lane.board
                or lane.producer_profile != "penny"
                or lane.reviewer_profile not in ("qc", "nucbox-qc")
                or lane.reviewer_profile != review_lane.reviewer_profile
                or type(reviewer_run_id) is not int or reviewer_run_id <= 0):
            raise ValueError("Unapproved native intake lanes")
        kb = hermes_review._kernel()
        task = kb.get_task(conn, task_id)
        if (task is None or task.status != "running"
                or task.current_run_id != reviewer_run_id
                or task.assignee != review_lane.reviewer_profile or not task.claim_lock
                or task.workspace_kind != "dir" or task.workspace_path != lane.workspace):
            raise ValueError("Stale or unapproved native review claim")
        events = kb.list_events(conn, task_id)
        claims = [e for e in events if e.kind == "claimed" and e.run_id == reviewer_run_id]
        handoffs = [e for e in events if e.kind == "review_requested"]
        if (not claims or not handoffs
                or claims[-1].payload.get("source_status") != "review"):
            raise ValueError("Native reviewer not dispatched from review")
        handoff = handoffs[-1]
        if (handoff.id >= claims[-1].id or handoff.payload.get("implementer") != "penny"
                or handoff.payload.get("reviewer") != lane.reviewer_profile):
            raise ValueError("Native reviewer provenance mismatch")
        producer = next((r for r in kb.list_runs(conn, task_id)
                         if r.id == handoff.run_id), None)
        if (producer is None or producer.outcome != "review_requested"
                or producer.profile != lane.producer_profile
                or not isinstance(producer.metadata, dict)):
            raise ValueError("Missing native producer submission")
        # The only acceptable archive key comes from the native producer run.
        request_hash = digest(producer.metadata.get("penny_review_request_sha256"),
                              "native archived request digest")
        request, artifacts = load_submission(lane.archive_root, request_hash,
                                             limits=limits, now=now)
        sub = request["submission"]
        if (request["task"]["task_id"] != task_id
                or request["task"]["producer_assignee"] != lane.producer_profile
                or request["task"]["producer_run_id"] != str(producer.id)
                or producer.metadata.get("penny_manifest_sha256") != sub["manifest_sha256"]
                or (sub["contract_id"], sub["contract_version"]) !=
                    (lane.contract_id, lane.contract_version)
                or tuple((r["id"], r["text"]) for r in request["acceptance_criteria"])
                    != lane.criteria
                or frozenset(artifacts) != lane.approved_paths):
            raise ValueError("Archived submission differs from approved native contract")
        # Reuse the acceptance adapter's full native provenance fence.
        snapshot, _ = hermes_review._snapshot(kb, conn, request, review_lane, reviewer_run_id)
        if snapshot.request_sha256 != request_hash:
            raise ValueError("Native review changed during intake")
        return request, artifacts
    except Exception as exc:
        logger.warning("Native review intake refused (%s)", type(exc).__name__)
        raise


def apply_archived_review(conn, task_id, result, *, submission_lane, review_lane,
                          reviewer_run_id, evidence):
    """Reload exact native-selected bytes and reuse the independent final gate.

    Trusted executor supplies actual independent evidence; this adapter does
    not issue receipts, make Good writable, or authorize release.
    """
    try:
        # Evidence artifacts must be derived here, not supplied by a caller/model.
        if type(evidence) is not dict or "artifacts" in evidence:
            raise ValueError("Archived artifact evidence is resolved by intake")
        request, artifacts = load_native_review(conn, task_id,
            submission_lane=submission_lane, review_lane=review_lane,
            reviewer_run_id=reviewer_run_id, limits=evidence["limits"], now=evidence["now"])
        return hermes_review.apply_review(conn, request, result, lane=review_lane,
            reviewer_run_id=reviewer_run_id, evidence={**evidence, "artifacts": dict(artifacts)})
    except Exception as exc:
        logger.warning("Archived review application refused (%s)", type(exc).__name__)
        raise
