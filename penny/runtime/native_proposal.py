"""Use native Hermes transitions for Research -> QC -> rework or CEO.

Only trusted bound-worker/transport code may call this adapter. The private
evidence archive must be protected; QC messages require authenticated receipts.
No new task, queue, scheduler, or model-facing authority.
"""
import logging
from time import time
from types import SimpleNamespace

from penny.qc.bound_runtime import _claim
from penny.qc.common import canonical_bytes, canonical_sha256
from penny.qc.private_record import persist_private_record
from penny.runtime.native_decision import validate_archive_root
from penny.runtime.native_decision_history import kernel, metadata
from penny.runtime.proposal_qc_receipt import verify_qc_receipt
from penny.runtime.native_proposal_history import (
    ACTIONS, MAX_BYTES, SCHEMA, intent_key, plan_from_history, profile,
    prove_terminal, read_intent, summary)

logger = logging.getLogger(__name__)


def apply_native_handoff(conn, lane, context, message, *, archive_root,
                         qc_receipt=None, qc_evidence=None, qc_key=None, max_qc_age=None, now):
    """Commit exactly one authenticated handoff, with an exclusive intent."""
    try:
        validate_archive_root(lane, archive_root)
        if context["task_id"] != lane.task_id or str(context["run_id"]) != message["run_id"]:
            raise ValueError("Foreign proposal worker")
        sender, recipient, _ = ACTIONS[message["action"]]
        # Derive QC authorization inside the trusted adapter. A bare digest
        # from a caller (or model) is no longer sufficient.
        verified_qc_sha256 = None
        if sender == "qc":
            verified_qc_sha256 = verify_qc_receipt(lane, message, qc_evidence,
                qc_receipt, key=qc_key, now=now, max_age=max_qc_age)
        elif any(value is not None for value in (qc_receipt, qc_evidence, qc_key, max_qc_age)):
            raise ValueError("Research cannot supply QC authorization")
        policy = SimpleNamespace(db=lane.db, submission=lane)
        phase = "review" if sender == "qc" else "ready"
        _claim(conn, context, policy, phase=phase, profile=profile(lane, sender))
        plan, run, _, _ = plan_from_history(conn, lane, message, archive_root=archive_root,
            verified_qc_sha256=verified_qc_sha256, now=now)
        if run.ended_at is not None or run.outcome is not None:
            raise ValueError("Proposal run is not active")
        key = intent_key(lane, run.id)
        row = {"schema":SCHEMA,"key":key,"message":message,
               "verified_qc_sha256":verified_qc_sha256, "qc_receipt":qc_receipt,
               "state_token":plan.state_token,"prepared_at":now}
        raw = canonical_bytes(row)
        if len(raw) > MAX_BYTES:
            raise ValueError("Proposal intent exceeds bound")
        persist_private_record(archive_root, key, raw, require_new=True)
        _claim(conn, context, policy, phase=phase, profile=profile(lane, sender))
        current, _, _, _ = plan_from_history(conn, lane, message, archive_root=archive_root,
            verified_qc_sha256=verified_qc_sha256, now=now)
        if current != plan:
            raise ValueError("Proposal fence changed before handoff")
        kb = kernel()
        if message["action"] == "request_changes":
            ok, target = kb.request_changes(conn, lane.task_id, reason=summary(message),
                                           expected_run_id=run.id)
            if ok is not True or target != profile(lane, recipient):
                raise RuntimeError("Native correction requires reconciliation")
        else:
            ok = kb.request_review(conn, lane.task_id, reviewer=profile(lane, recipient),
                summary=summary(message), metadata=metadata(message), expected_run_id=run.id)
            if ok is not True:
                raise RuntimeError("Native handoff requires reconciliation")
        recovered = reconcile_native_handoff(conn, lane, run.id,
            archive_root=archive_root, now=max(now, int(time())))
        if recovered["status"] != "reconciled":
            raise RuntimeError("Native handoff lacks terminal proof")
        return {**recovered, "native_mutation":True}
    except Exception as exc:
        logger.warning("Native proposal handoff stopped (%s); reconcile before retry", type(exc).__name__)
        raise


def reconcile_native_handoff(conn, lane, run_id, *, archive_root, now):
    """Recover only an exact historical handoff. Never call a native mutation."""
    try:
        validate_archive_root(lane, archive_root)
        if type(run_id) is not int or run_id <= 0:
            raise ValueError("Invalid native proposal run")
        row = read_intent(archive_root, lane, run_id)
        message = row["message"]
        plan, run, claim, events = plan_from_history(conn, lane, message,
            archive_root=archive_root, verified_qc_sha256=row["verified_qc_sha256"], now=now)
        if plan.state_token != row["state_token"]:
            raise ValueError("Proposal intent fence differs")
        if run.ended_at is None and run.outcome is None:
            return {"status":"pending", "native_mutation":False}
        terminal = [e for e in events if e.run_id == run_id and e.kind in
                    ("review_requested","changes_requested","completed","blocked")]
        if len(terminal) != 1:
            raise ValueError("Missing unique native proposal terminal event")
        state = prove_terminal(lane, run, claim, terminal[0], row, now=now)
        if state != plan.next_state:
            raise ValueError("Native proposal state differs")
        return {"status":"reconciled","state":state,
                "message_sha256":canonical_sha256(message),
                "revision_sha256":plan.revision_sha256,"native_mutation":False}
    except Exception as exc:
        logger.warning("Native proposal recovery refused (%s)", type(exc).__name__)
        raise
