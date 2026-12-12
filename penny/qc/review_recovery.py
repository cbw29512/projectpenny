"""Reconcile a durable review intent against native terminal history.

Never execute or repeat a scheduler transition here. Pending or conflicting
history stays unresolved. An exact terminal receipt may be restored safely.
"""
from dataclasses import asdict
import logging

from . import hermes_review
from .common import canonical_bytes, canonical_sha256, exact_object
from .handoff import ReviewSnapshot, plan_handoff
from .ollama_transport import strict_json
from .private_record import read_private_record
from .review_receipt import intent_key, persist_applied, transition_reason
from .submission_archive import load_submission
from .good_promotion import verify_prepared_good

logger = logging.getLogger(__name__)


def _terminal_proof(kb, run, event, plan, request, result):
    ref = "QC result sha256:" + plan.result_sha256
    if plan.action == "prepare_promotion":
        expected = {"penny_review_request_sha256": plan.request_sha256,
                    "penny_qc_result_sha256": plan.result_sha256,
                    "penny_manifest_sha256": plan.manifest_sha256}
        if (run.outcome != "completed" or run.status != "done" or event.kind != "completed"
                or run.summary != ref or not isinstance(run.metadata, dict)
                or any(run.metadata.get(k) != v for k, v in expected.items())):
            raise ValueError("Native completion does not bind exact review")
    elif plan.action == "request_changes":
        reason = str(kb.redact_review_value(transition_reason(plan, result))).strip()
        if (run.outcome != "changes_requested" or event.kind != "changes_requested"
                or run.status not in ("ready", "todo") or run.summary != reason
                or event.payload.get("reason") != reason
                or event.payload.get("implementer") != request["task"]["producer_assignee"]
                or event.payload.get("reviewer") != run.profile
                or event.payload.get("status") != run.status):
            raise ValueError("Native correction does not bind exact review")
    elif plan.action == "block":
        reason = transition_reason(plan, result)
        if (run.outcome != "blocked" or run.status != "blocked"
                or event.kind not in ("blocked", "block_loop_detected")
                or event.payload.get("source_status") != "review"
                or run.summary != reason or event.payload.get("reason") != reason):
            raise ValueError("Native block does not bind exact review")
    else:
        raise ValueError("Unexpected recovery action")


def reconcile_review(conn, task_id, *, submission_lane, review_lane,
                     reviewer_run_id, receipt_root, good_root, limits, now,
                     read_only=False):
    """Recover only a proven historical transition, never authorize new work.

    The trusted runtime pins the board, owns protected roots, and authenticates
    the recovery caller. Persisted intent is already gate-validated evidence;
    revalidate its contents using the original approved settings.
    """
    try:
        if type(read_only) is not bool:
            raise ValueError("Invalid recovery mode")
        lane = submission_lane
        if (lane.board != "penny-business" or review_lane.board != lane.board
                or lane.producer_profile != "penny"
                or lane.reviewer_profile not in ("qc", "nucbox-qc")
                or review_lane.reviewer_profile != lane.reviewer_profile
                or type(reviewer_run_id) is not int or reviewer_run_id <= 0):
            raise ValueError("Unapproved recovery lane")
        key = intent_key(lane.board, task_id, reviewer_run_id)
        cap = limits.max_payload_bytes * (4 + limits.max_criteria * limits.max_artifacts
                                          + limits.max_checks)
        raw = read_private_record(receipt_root, key, max_bytes=cap)
        intent = exact_object(strict_json(raw), ("schema", "intent_id", "reviewer_run_id",
            "request_sha256", "state_token", "action", "result", "evidence"), "review intent")
        if (canonical_bytes(intent) != raw or intent["schema"] != "penny.review-intent/v1"
                or intent["intent_id"] != key or intent["reviewer_run_id"] != reviewer_run_id):
            raise ValueError("Invalid recovery intent identity")
        gate = dict(intent["evidence"])
        if gate.pop("limits") != asdict(limits) or gate["now"] > now:
            raise ValueError("Recovery evidence configuration mismatch")
        gate["limits"] = limits
        gate["required_check_ids"] = frozenset(gate["required_check_ids"])
        request, artifacts = load_submission(lane.archive_root, intent["request_sha256"],
                                             limits=limits, now=now)
        sub, task = request["submission"], request["task"]
        if (task["task_id"] != task_id or task["board"] != lane.board
                or task["producer_assignee"] != lane.producer_profile
                or (sub["contract_id"], sub["contract_version"]) !=
                   (lane.contract_id, lane.contract_version)
                or tuple((r["id"], r["text"]) for r in request["acceptance_criteria"]) != lane.criteria
                or frozenset(artifacts) != lane.approved_paths):
            raise ValueError("Recovery archive differs from approved contract")
        kb = hermes_review._kernel()
        runs = {r.id: r for r in kb.list_runs(conn, task_id)}
        run = runs.get(reviewer_run_id)
        if run is None or run.profile != review_lane.reviewer_profile:
            raise ValueError("Recovery reviewer run missing or mismatched")
        if run.ended_at is None or run.outcome is None:
            return {"status": "pending", "intent_id": key, "native_mutation": False}
        events = kb.list_events(conn, task_id)
        claims = [e for e in events if e.kind == "claimed" and e.run_id == reviewer_run_id]
        if len(claims) != 1 or claims[0].payload.get("source_status") != "review":
            raise ValueError("Recovery reviewer provenance missing")
        handoffs = [e for e in events if e.kind == "review_requested" and e.id < claims[0].id]
        producer = runs.get(handoffs[-1].run_id) if handoffs else None
        if (producer is None or str(producer.id) != task["producer_run_id"]
                or producer.profile != lane.producer_profile or producer.outcome != "review_requested"
                or handoffs[-1].payload.get("implementer") != lane.producer_profile
                or handoffs[-1].payload.get("reviewer") != lane.reviewer_profile
                or not isinstance(producer.metadata, dict)
                or producer.metadata.get("penny_review_request_sha256") != intent["request_sha256"]
                or producer.metadata.get("penny_manifest_sha256") != sub["manifest_sha256"]):
            raise ValueError("Recovery producer provenance mismatch")
        used = sum(e.kind == "changes_requested" and e.id < claims[0].id for e in events)
        snapshot = ReviewSnapshot(intent["request_sha256"], intent["state_token"], "review",
                                  used, review_lane.correction_limit,
                                  expected_worker_id=review_lane.worker_id)
        result = intent["result"]
        gate["artifacts"] = dict(artifacts)
        plan = plan_handoff(snapshot, result, request, evidence=gate)
        if (plan.action != intent["action"] or not run.started_at <= result["reviewed_at"] <= run.ended_at
                or any(r["finished_at"] < run.started_at for r in gate["execution_records"])):
            raise ValueError("Recovery plan or execution interval differs")
        terminal = [e for e in events if e.run_id == reviewer_run_id and
                    e.kind in ("completed", "changes_requested", "blocked", "block_loop_detected")]
        if len(terminal) != 1 or terminal[0].id <= claims[0].id:
            raise ValueError("No unique matching native terminal event")
        _terminal_proof(kb, run, terminal[0], plan, request, result)
        if plan.action == "prepare_promotion":
            verify_prepared_good(good_root, request, limits=limits, now=now)
        applied = {"task_id": task_id, "reviewer_run_id": reviewer_run_id,
                   "action": plan.action, "result_sha256": plan.result_sha256}
        if read_only:
            # A dashboard is not a recovery authority. Require the existing
            # applied record and compare it byte-for-byte; never create it.
            expected = {"schema": "penny.review-applied/v1", "intent_id": key,
                        "intent_sha256": canonical_sha256(intent), "native": applied}
            applied_key = canonical_sha256({"intent_id": key, "kind": "applied"})
            if read_private_record(receipt_root, applied_key, max_bytes=16384) != canonical_bytes(expected):
                raise ValueError("Existing applied receipt differs")
            observations = gate["observations"]  # Already revalidated by plan_handoff.
            return {**applied, "intent_id": key, "receipt_sha256": canonical_sha256(expected),
                    "status": "reconciled", "native_mutation": False,
                    "verdict": result["verdict"], "reviewed_at": result["reviewed_at"],
                    "worker": review_lane.worker_id, "revision": result["revision"],
                    "observations": len(observations),
                    "input_tokens": sum(row["prompt_eval_count"] for row in observations),
                    "output_tokens": sum(row["eval_count"] for row in observations)}
        receipt = persist_applied(receipt_root, key, intent, applied)
        return {**receipt, "status": "reconciled", "native_mutation": False}
    except Exception as exc:
        logger.warning("Native review recovery refused (%s)", type(exc).__name__)
        raise
