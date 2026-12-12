"""One native review cycle; Hermes remains the only scheduler."""
import logging

from .hermes_review_finalize import finalize_archived_review
from .hermes_review_intake import load_native_review
from .verdict_assembly import assemble_verdict

logger = logging.getLogger(__name__)


def run_review_cycle(conn, task_id, *, submission_lane, review_lane,
                     reviewer_run_id, limits, now, evidence, failure_summaries,
                     receipt_root, good_root):
    """Assemble then finalize one independently collected evidence set.

    Trusted caller supplies the authenticated runner evidence, verifies actual
    execution logs and binds the configuration to the approved contract.
    This function never accepts a supplied result, task status or artifact bytes.
    No retry, new task, model selection or independent dispatch.
    """
    try:
        if (type(evidence) is not dict or "artifacts" in evidence
                or "limits" in evidence or "now" in evidence
                or "expected_worker_id" in evidence):
            raise ValueError("Native review cycle selects artifact identity and limits")
        request, artifacts = load_native_review(conn, task_id,
            submission_lane=submission_lane, review_lane=review_lane,
            reviewer_run_id=reviewer_run_id, limits=limits, now=now)
        trusted = {**evidence, "limits": limits, "now": now}
        result = assemble_verdict(request,
            evidence={**trusted, "artifacts": dict(artifacts)},
            expected_worker_id=review_lane.worker_id,
            failure_summaries=failure_summaries)
        # Finalizer re-resolves the native archive and rechecks the full gate.
        return finalize_archived_review(conn, task_id, result,
            submission_lane=submission_lane, review_lane=review_lane,
            reviewer_run_id=reviewer_run_id, evidence=trusted,
            receipt_root=receipt_root, good_root=good_root)
    except Exception as exc:
        logger.warning("Native review cycle stopped (%s)", type(exc).__name__)
        raise
