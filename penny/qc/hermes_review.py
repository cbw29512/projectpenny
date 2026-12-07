"""Apply a verified QC decision to the existing native Hermes review run.

Call only from the trusted MacBook scheduler-side reviewer adapter, never as
a general model tool. The connection, evidence, reviewer selection, correction
budget and Good directory are independently provisioned by the deployment.
No second queue, direct SQL writes, force transitions or producer self-approval.
"""
from dataclasses import dataclass
import json
import logging

from .common import canonical_bytes, canonical_sha256
from .handoff import ReviewSnapshot, plan_handoff
from .workspace_capture import capture_artifacts

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class NativeReviewLane:
    # The native MacBook reviewer profile can orchestrate NucBox inspection.
    # Profile identity and the authenticated QC worker identity are distinct.
    board: str
    reviewer_profile: str
    worker_id: str
    correction_limit: int | None
    good_workspace: str | None = None


def _kernel():
    # Imported only on the Hermes host, not on the NucBox model endpoint.
    from hermes_cli import kanban_db
    return kanban_db


def _snapshot(kb, conn, request, lane, run_id):
    if type(lane) is not NativeReviewLane or lane.board != "penny-business":
        raise ValueError("Unapproved native review lane")
    task_info = request["task"]
    if task_info["board"] != lane.board:
        raise ValueError("Review board mismatch")
    if type(run_id) is not int or run_id <= 0:
        raise ValueError("Missing native reviewer run identity")
    tid = task_info["task_id"]
    task = kb.get_task(conn, tid)
    if (task is None or task.status != "running" or task.current_run_id != run_id
            or task.assignee != lane.reviewer_profile or not task.claim_lock):
        raise ValueError("Stale or unowned native reviewer run")
    if lane.reviewer_profile.casefold() == task_info["producer_assignee"].casefold():
        raise ValueError("Producer cannot own independent review")
    runs = {run.id: run for run in kb.list_runs(conn, tid)}
    review = runs.get(run_id)
    if (review is None or review.profile != lane.reviewer_profile
            or review.ended_at is not None or review.outcome is not None):
        raise ValueError("Native reviewer run is not active")
    events = kb.list_events(conn, tid)
    claims = [e for e in events if e.kind == "claimed" and e.run_id == run_id]
    handoffs = [e for e in events if e.kind == "review_requested"]
    if not claims or not handoffs or claims[-1].payload.get("source_status") != "review":
        raise ValueError("Native run was not dispatched from review")
    handoff = handoffs[-1]
    producer = runs.get(handoff.run_id)
    if (producer is None or producer.outcome != "review_requested"
            or str(producer.id) != task_info["producer_run_id"]
            or producer.profile != task_info["producer_assignee"]
            or handoff.payload.get("implementer") != producer.profile
            or handoff.payload.get("reviewer") != lane.reviewer_profile
            or handoff.id >= claims[-1].id):
        raise ValueError("Native submission or reviewer provenance mismatch")
    request_hash = canonical_sha256(request)
    if (not isinstance(producer.metadata, dict)
            or producer.metadata.get("penny_review_request_sha256") != request_hash):
        raise ValueError("Native submission is not bound to this immutable request")
    used = sum(e.kind == "changes_requested" for e in events)
    token = canonical_sha256({"task": tid, "run": run_id,
        "claim": task.claim_lock, "handoff": handoff.id, "request": request_hash})
    return ReviewSnapshot(request_hash, token, "review", used, lane.correction_limit,
                          expected_worker_id=lane.worker_id), review.started_at


def apply_review(conn, request, result, *, lane, reviewer_run_id, evidence):
    """Revalidate current review and call native fenced transitions.

    The caller must authenticate the actual reviewer transport and retain
    execution/semantic evidence and an immutable result before entry. For pass,
    Good must already contain exactly the submitted bytes in its protected
    per-revision directory; its existence alone is never acceptance.
    A failed CAS must be reconciled from Hermes, not blindly replayed.
    """
    try:
        kb = _kernel()
        request = json.loads(canonical_bytes(request))
        result = json.loads(canonical_bytes(result))
        snapshot, started = _snapshot(kb, conn, request, lane, reviewer_run_id)
        plan = plan_handoff(snapshot, result, request, evidence=evidence)
        if (result["reviewed_at"] < started
                or any(row["finished_at"] < started for row in evidence["execution_records"])):
            raise ValueError("Review evidence predates the active reviewer run")
        if plan.action == "prepare_promotion":
            if lane.good_workspace is None:
                raise ValueError("Verified Good promotion is missing")
            capture_artifacts(request, approved_workspace=lane.good_workspace,
                approved_paths=frozenset(row["relative_path"] for row in request["artifacts"]),
                limits=evidence["limits"], now=evidence["now"])
        # Re-check the actual native claim after evidence and filesystem work.
        current, _ = _snapshot(kb, conn, request, lane, reviewer_run_id)
        if current != snapshot:
            raise ValueError("Native review changed before transition")
        ref = "QC result sha256:" + plan.result_sha256
        findings = [f"{row['id']}: {row['summary']}" for row in result["findings"]
                    if row["id"] in plan.finding_ids]
        reason = "; ".join([plan.reason, *findings, *plan.limitations, ref])
        if plan.action == "request_changes":
            ok, detail = kb.request_changes(conn, plan.task_id, reason=reason,
                                            expected_run_id=reviewer_run_id)
            if not ok or detail != request["task"]["producer_assignee"]:
                raise RuntimeError("Native correction transition requires reconciliation")
        elif plan.action == "block":
            # Do not label all infrastructure limitations as owner dependencies.
            ok = kb.block_task(conn, plan.task_id, reason=reason,
                               expected_run_id=reviewer_run_id)
        elif plan.action == "prepare_promotion":
            ok = kb.complete_task(conn, plan.task_id, summary=ref,
                metadata={"penny_review_request_sha256": plan.request_sha256,
                          "penny_qc_result_sha256": plan.result_sha256,
                          "penny_manifest_sha256": plan.manifest_sha256},
                expected_run_id=reviewer_run_id)
        else:
            raise ValueError("Unexpected native review action")
        if ok is not True:
            raise RuntimeError("Native review transition refused; reconcile before retry")
        # This reports the native mutation, not public release or owner approval.
        return {"task_id": plan.task_id, "reviewer_run_id": reviewer_run_id,
                "action": plan.action, "result_sha256": plan.result_sha256}
    except Exception as exc:
        logger.warning("Native QC transition refused (%s)", type(exc).__name__)
        raise
