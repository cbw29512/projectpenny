"""Durable verified decision -> prepared Good -> fenced native transition."""
from dataclasses import asdict, replace
import json
import logging
from pathlib import Path

from . import hermes_review
from .common import canonical_bytes, canonical_sha256
from .good_promotion import prepare_good
from .handoff import plan_handoff
from .hermes_review_intake import load_native_review
from .private_record import persist_private_record

logger = logging.getLogger(__name__)


def finalize_archived_review(conn, task_id, result, *, submission_lane, review_lane,
                             reviewer_run_id, evidence, receipt_root, good_root):
    """Trusted runtime entry point, never a model tool.

    Authenticate the runner and verify actual log bytes before calling.
    Keep a single durable intent per native review run. Any uncertain native
    outcome requires explicit reconciliation, not a repeated mutation.
    """
    try:
        if type(evidence) is not dict or "artifacts" in evidence:
            raise ValueError("Artifact evidence must be selected by native intake")
        # Snapshot all JSON evidence; preserve typed validator configuration.
        limits = evidence["limits"]
        checks = evidence["required_check_ids"]
        if type(checks) not in (set, frozenset):
            raise ValueError("Trusted check set missing")
        portable = json.loads(canonical_bytes({k: v for k, v in evidence.items()
            if k not in ("limits", "required_check_ids")}))
        gate = {**portable, "limits": limits, "required_check_ids": frozenset(checks)}
        result = json.loads(canonical_bytes(result))
        request, artifacts = load_native_review(conn, task_id,
            submission_lane=submission_lane, review_lane=review_lane,
            reviewer_run_id=reviewer_run_id, limits=limits, now=gate["now"])
        gate["artifacts"] = dict(artifacts)
        kb = hermes_review._kernel()
        snapshot, started = hermes_review._snapshot(kb, conn, request, review_lane, reviewer_run_id)
        plan = plan_handoff(snapshot, result, request, evidence=gate)
        if (result["reviewed_at"] < started
                or any(row["finished_at"] < started for row in gate["execution_records"])):
            raise ValueError("Review evidence predates active reviewer run")
        # Disjoint roots prevent accidental promotion into producer/evidence storage.
        roots = [Path(p).resolve(strict=True) for p in (submission_lane.workspace,
            submission_lane.archive_root, receipt_root, good_root)]
        for i, a in enumerate(roots):
            for b in roots[i+1:]:
                if a.is_relative_to(b) or b.is_relative_to(a):
                    raise ValueError("Producer, archive, receipt and Good roots must be disjoint")
        if review_lane.good_workspace is not None:
            raise ValueError("Good destination is selected by finalizer")
        key = canonical_sha256({"board": review_lane.board, "task_id": task_id,
                                "reviewer_run_id": reviewer_run_id})
        intent = {"schema": "penny.review-intent/v1", "intent_id": key,
            "reviewer_run_id": reviewer_run_id, "request_sha256": plan.request_sha256,
            "state_token": plan.state_token, "action": plan.action, "result": result,
            "evidence": {**portable, "limits": asdict(limits),
                         "required_check_ids": sorted(checks)}}
        # This record contains verified observations and log digests, not raw
        # execution logs. The authenticated runner retains those separately.
        raw = canonical_bytes(intent)
        cap = limits.max_payload_bytes * (4 + limits.max_criteria * limits.max_artifacts
                                          + limits.max_checks)
        if len(raw) > cap:
            raise ValueError("Review intent exceeds configured evidence bound")
        if hermes_review._snapshot(kb, conn, request, review_lane, reviewer_run_id)[0] != snapshot:
            raise ValueError("Native review changed before durable intent")
        persist_private_record(receipt_root, key, raw, require_new=True)
        lane = review_lane
        if plan.action == "prepare_promotion":
            good = prepare_good(good_root, request, artifacts, limits=limits, now=gate["now"])
            lane = replace(lane, good_workspace=good)
        # The existing final gate and native run fence are checked again here.
        # A failed native call leaves the intent/prepared files for reconciliation.
        if hermes_review._snapshot(kb, conn, request, review_lane, reviewer_run_id)[0] != snapshot:
            raise ValueError("Native review changed before final application")
        applied = hermes_review.apply_review(conn, request, result, lane=lane,
            reviewer_run_id=reviewer_run_id, evidence=gate)
        receipt = {"schema": "penny.review-applied/v1", "intent_id": key,
                   "intent_sha256": canonical_sha256(intent), "native": applied}
        applied_key = canonical_sha256({"intent_id": key, "kind": "applied"})
        persist_private_record(receipt_root, applied_key, canonical_bytes(receipt), require_new=True)
        return {**applied, "intent_id": key, "receipt_sha256": canonical_sha256(receipt)}
    except Exception as exc:
        logger.warning("Native review finalization stopped (%s)", type(exc).__name__)
        raise
