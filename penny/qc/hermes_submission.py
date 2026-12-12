"""Trusted native producer-to-review adapter; not a model tool or scheduler."""
from dataclasses import dataclass
import json
import logging

from .common import canonical_bytes, canonical_sha256
from .request import validate_review_request
from .submission_archive import archive_submission
from .workspace_capture import capture_artifacts

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class NativeSubmissionLane:
    # Provisioned by the owner/runtime, never by model output.
    board: str
    producer_profile: str
    reviewer_profile: str
    workspace: str
    archive_root: str
    approved_paths: frozenset
    contract_id: str
    contract_version: str
    criteria: tuple  # ordered (id, text) pairs from the approved contract


def _kernel():
    from hermes_cli import kanban_db
    return kanban_db


def _snapshot(kb, conn, request, lane, run_id):
    task_id = request["task"]["task_id"]
    task = kb.get_task(conn, task_id)
    if (task is None or task.status != "running" or task.current_run_id != run_id
            or task.assignee != lane.producer_profile or not task.claim_lock
            or task.workspace_kind != "dir" or task.workspace_path != lane.workspace):
        raise ValueError("Stale or unapproved native producer claim")
    run = next((row for row in kb.list_runs(conn, task_id) if row.id == run_id), None)
    if (run is None or run.profile != lane.producer_profile
            or run.ended_at is not None or run.outcome is not None
            or run.claim_lock != task.claim_lock
            or request["submission"]["submitted_at"] < run.started_at):
        raise ValueError("Invalid producer run or submission timestamp")
    claims = [row for row in kb.list_events(conn, task_id)
              if row.kind == "claimed" and row.run_id == run_id]
    if not claims or claims[-1].payload.get("source_status", "ready") != "ready":
        raise ValueError("Submission must originate in a producer run, not review")
    return (task.claim_lock, claims[-1].id, run.started_at)


def validate_submission_request(request, *, lane, producer_run_id, limits, now):
    """Share the exact contract validation between submission and recovery."""
    try:
        if (type(lane) is not NativeSubmissionLane or lane.board != "penny-business"
                or lane.producer_profile != "penny"
                or lane.reviewer_profile not in ("qc", "nucbox-qc")
                or type(producer_run_id) is not int or producer_run_id <= 0):
            raise ValueError("Unapproved producer/reviewer lane")
        request = json.loads(canonical_bytes(request))
        validate_review_request(request, limits=limits, now=now)
        task, sub = request["task"], request["submission"]
        if (task["board"], task["producer_assignee"], task["producer_run_id"]) != (
                lane.board, lane.producer_profile, str(producer_run_id)):
            raise ValueError("Submission identity differs from native lane")
        if ((sub["contract_id"], sub["contract_version"]) !=
                (lane.contract_id, lane.contract_version)
                or tuple((row["id"], row["text"]) for row in
                         request["acceptance_criteria"]) != lane.criteria):
            raise ValueError("Submission criteria differ from approved contract")
        if frozenset(row["relative_path"] for row in request["artifacts"]) != lane.approved_paths:
            raise ValueError("Submitted artifacts differ from approved allowlist")
        return request
    except Exception as exc:
        logger.warning("Native submission contract refused (%s)", type(exc).__name__)
        raise


def submit_for_review(conn, request, *, lane, producer_run_id, limits, now):
    """Capture/archive and call the native run-fenced handoff exactly once.

    Caller must authenticate the producer run, pin the board connection,
    resolve the approved contract/revision and quiesce artifact writes.
    The lane and request are trusted-runtime inputs, not direct agent arguments.
    Archive success is not review acceptance; native refusal requires reconciliation.
    """
    try:
        request = validate_submission_request(request, lane=lane,
            producer_run_id=producer_run_id, limits=limits, now=now)
        task, sub = request["task"], request["submission"]
        kb = _kernel()
        snapshot = _snapshot(kb, conn, request, lane, producer_run_id)
        captured = capture_artifacts(request, approved_workspace=lane.workspace,
            approved_paths=lane.approved_paths, limits=limits, now=now)
        request_hash = archive_submission(lane.archive_root, request, captured,
                                          limits=limits, now=now)
        if request_hash != canonical_sha256(request):
            raise ValueError("Archived request digest mismatch")
        if _snapshot(kb, conn, request, lane, producer_run_id) != snapshot:
            raise ValueError("Native producer claim changed during capture")
        # Use the existing native transition: the same run owns provenance.
        ok = kb.request_review(conn, task["task_id"], reviewer=lane.reviewer_profile,
            summary="Immutable submission archived for independent QC.",
            metadata={"penny_review_request_sha256": request_hash,
                      "penny_manifest_sha256": sub["manifest_sha256"]},
            expected_run_id=producer_run_id)
        if ok is not True:
            raise RuntimeError("Native submission refused; reconcile before retry")
        return {"task_id": task["task_id"], "producer_run_id": producer_run_id,
                "reviewer": lane.reviewer_profile, "request_sha256": request_hash}
    except Exception as exc:
        logger.warning("Native submission refused (%s)", type(exc).__name__)
        raise
