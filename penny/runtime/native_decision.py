"""Apply a bound CEO decision and durably return feedback to Research.

Call only from the trusted native gateway/qualified transport adapter.
This module does not expose a tool, enroll a profile, or create tasks.
"""
import logging
from pathlib import Path
from types import SimpleNamespace

from penny.qc.bound_runtime import _claim
from penny.qc.common import canonical_bytes, canonical_sha256, exact_object
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import persist_private_record, read_private_record
from penny.runtime.decision_archive import persist_decision, MAX_RECORD_BYTES
from penny.runtime.decision_learning import AppliedDecision, decision_learning
from penny.runtime.native_decision_history import kernel, metadata, prove_decision_input

logger = logging.getLogger(__name__)
SCHEMA = "penny.native-decision-intent/v1"


def validate_archive_root(lane, archive_root):
    root = Path(archive_root)
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise ValueError("Noncanonical decision archive")
    for value in (lane.workspace, lane.db):
        other = Path(value).resolve(strict=True)
        if root.is_relative_to(other) or other.is_relative_to(root):
            raise ValueError("Decision archive overlaps native workspace or DB")


def intent_key(lane, run_id):
    return canonical_sha256({"kind":"proposal-decision-intent", "board":lane.board,
                             "task":lane.task_id, "run":run_id})


def summary(message):
    return "Penny proposal decision sha256:" + canonical_sha256(message)


def apply_native_decision(conn, lane, context, message, detail, qc_message, *,
                          verified_qc_sha256, archive_root, now):
    """Authenticate the exact bound CEO run, then call native completion once.

    The protected intent precedes the transition. If the transition or
    acknowledgement fails, recover on a fresh native connection; never replay
    an uncertain mutation. Completing this proposal is not production approval.
    """
    try:
        if context["task_id"] != lane.task_id:
            raise ValueError("Foreign CEO task")
        validate_archive_root(lane, archive_root)
        policy = SimpleNamespace(db=lane.db, submission=lane)
        _claim(conn, context, policy, phase="review", profile="penny")
        plan, run, _, _ = prove_decision_input(conn, lane, message, qc_message,
            verified_qc_sha256=verified_qc_sha256, now=now)
        if run.id != context["run_id"] or run.ended_at is not None or run.outcome is not None:
            raise ValueError("CEO decision run is not current")
        # Validate rationale and proposed lesson before taking the irreversible
        # native transition. The final receipt timestamp comes from Hermes.
        decision_learning(message, detail, AppliedDecision(plan.message_sha256,
            lane.proposal_id, plan.revision_sha256, plan.next_state, now), now=now)
        key = intent_key(lane, run.id)
        intent = {"schema":SCHEMA, "key":key, "message":message, "detail":detail,
            "qc_message":qc_message, "verified_qc_sha256":verified_qc_sha256,
            "state_token":plan.state_token, "prepared_at":now}
        raw = canonical_bytes(intent)
        if len(raw) > MAX_RECORD_BYTES:
            raise ValueError("Decision intent exceeds archive bound")
        persist_private_record(archive_root, key, raw, require_new=True)
        _claim(conn, context, policy, phase="review", profile="penny")
        current, _, _, _ = prove_decision_input(conn, lane, message, qc_message,
            verified_qc_sha256=verified_qc_sha256, now=now)
        if current != plan:
            raise ValueError("CEO decision changed before application")
        ok = kernel().complete_task(conn, lane.task_id, summary=summary(message),
            metadata=metadata(message), expected_run_id=run.id)
        if ok is not True:
            raise RuntimeError("Native decision refused; reconcile intent")
        # Native end timestamp is authoritative. Allow elapsed execution time
        # without accepting a caller-provided fabricated completion timestamp.
        from time import time
        recovered = reconcile_native_decision(conn, lane, run.id, archive_root=archive_root,
                                              now=max(now, int(time())))
        if recovered["status"] != "reconciled":
            raise RuntimeError("Native decision acknowledgement lacks durable proof")
        return {**recovered, "native_mutation": True}
    except Exception as exc:
        logger.warning("Native decision stopped (%s); reconcile before retry", type(exc).__name__)
        raise


def reconcile_native_decision(conn, lane, run_id, *, archive_root, now):
    """Recover exact terminal decision and private learning, never mutate Hermes."""
    try:
        if type(run_id) is not int or run_id <= 0:
            raise ValueError("Invalid native decision run")
        validate_archive_root(lane, archive_root)
        key = intent_key(lane, run_id)
        raw = read_private_record(archive_root, key, max_bytes=MAX_RECORD_BYTES)
        intent = exact_object(strict_json(raw), ("schema","key","message","detail",
            "qc_message","verified_qc_sha256","state_token","prepared_at"), "decision intent")
        if (intent["schema"] != SCHEMA or intent["key"] != key or canonical_bytes(intent) != raw
                or intent["message"]["run_id"] != str(run_id)):
            raise ValueError("Invalid native decision intent")
        message = intent["message"]
        plan, run, claim, events = prove_decision_input(conn, lane, message, intent["qc_message"],
            verified_qc_sha256=intent["verified_qc_sha256"], now=now)
        if plan.state_token != intent["state_token"]:
            raise ValueError("Native decision fence changed")
        if run.ended_at is None and run.outcome is None:
            return {"status":"pending", "native_mutation":False}
        terminal = [e for e in events if e.run_id == run_id and e.kind == "completed"]
        if (run.outcome != "completed" or run.status != "done" or len(terminal) != 1
                or terminal[0].id <= claim.id
                or type(intent["prepared_at"]) is not int
                or not run.started_at <= intent["prepared_at"] <= run.ended_at <= now
                or run.summary != summary(message) or not isinstance(run.metadata, dict)
                or any(run.metadata.get(k) != v for k, v in metadata(message).items())):
            raise ValueError("Native terminal decision does not bind exact intent")
        receipt = AppliedDecision(plan.message_sha256, lane.proposal_id,
            plan.revision_sha256, plan.next_state, run.ended_at)
        record_key = persist_decision(archive_root, message, intent["detail"], receipt, now=now)
        return {"status":"reconciled", "native_mutation":False, "state":receipt.state,
                "message_sha256":record_key, "receipt":receipt}
    except Exception as exc:
        logger.warning("Native decision reconciliation refused (%s)", type(exc).__name__)
        raise
