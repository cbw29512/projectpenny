"""Recover a proven native producer handoff without submitting it again."""
import logging
import os
from pathlib import Path
from time import time

from . import hermes_submission
from .common import canonical_sha256
from .native_manifest import build_request
from .submission_archive import load_submission

logger = logging.getLogger(__name__)


def reconcile_submission(conn, request, *, lane, producer_run_id, claim_lock,
                         limits, now):
    """Recover the exact archived request only after a proven native handoff.

    This is trusted bound-worker code, never a model tool. The caller already
    authenticated the original active worker. Its historical PID/lease event,
    terminal producer run and native review_requested event must all agree.
    No current-state transition, retry, or new archive is issued here.
    """
    try:
        request = hermes_submission.validate_submission_request(request, lane=lane,
            producer_run_id=producer_run_id, limits=limits, now=now)
        task_id = request["task"]["task_id"]
        request_hash = canonical_sha256(request)
        kb = hermes_submission._kernel()
        runs = [r for r in kb.list_runs(conn, task_id) if r.id == producer_run_id]
        if len(runs) != 1:
            raise ValueError("Missing unique native producer run")
        run = runs[0]
        if (run.profile != lane.producer_profile or run.outcome != "review_requested"
                or run.ended_at is None or not isinstance(run.metadata, dict)
                or not run.started_at <= request["submission"]["submitted_at"] <= run.ended_at
                or run.ended_at > now
                or run.metadata.get("penny_review_request_sha256") != request_hash
                or run.metadata.get("penny_manifest_sha256") != request["submission"]["manifest_sha256"]):
            raise ValueError("Native producer handoff is not proven")
        events = [e for e in kb.list_events(conn, task_id) if e.run_id == producer_run_id]
        claims = [e for e in events if e.kind == "claimed"]
        handoffs = [e for e in events if e.kind == "review_requested"]
        bindings = [e for e in events if e.kind == "worker_bound"]
        if (len(claims) != 1 or len(handoffs) != 1 or not bindings
                or claims[0].payload.get("source_status", "ready") != "ready"
                or not claims[0].id < bindings[-1].id < handoffs[0].id
                or not claim_lock or bindings[-1].payload.get("claim_lock") != claim_lock
                or bindings[-1].payload.get("pid") != os.getpid()
                or handoffs[0].payload.get("implementer") != lane.producer_profile
                or handoffs[0].payload.get("reviewer") != lane.reviewer_profile):
            raise ValueError("Native producer handoff provenance mismatch")
        archived, artifacts = load_submission(lane.archive_root, request_hash,
                                             limits=limits, now=now)
        if archived != request or frozenset(artifacts) != lane.approved_paths:
            raise ValueError("Recovered submission differs from approved archive")
        return {"task_id": task_id, "producer_run_id": producer_run_id,
                "reviewer": lane.reviewer_profile, "request_sha256": request_hash}
    except Exception as exc:
        logger.warning("Native submission recovery refused (%s)", type(exc).__name__)
        raise


def submit_with_recovery(context, policy, connect, *, claim):
    """Run one authenticated submission; reconcile an uncertain outcome once."""
    request = None
    attempted = False
    try:
        with connect(Path(policy.db)) as conn:
            claim(conn, context, policy, phase="ready", profile=policy.submission.producer_profile)
            now = int(time())
            request = build_request(context["task_id"], context["run_id"],
                lane=policy.submission, artifact_kinds=policy.artifact_kinds,
                limits=policy.limits, now=now)
            claim(conn, context, policy, phase="ready", profile=policy.submission.producer_profile)
            attempted = True
            return hermes_submission.submit_for_review(conn, request, lane=policy.submission,
                producer_run_id=context["run_id"], limits=policy.limits, now=now)
    except Exception:
        if attempted:
            try:
                # The old connection has closed; require durable native proof.
                with connect(Path(policy.db)) as conn:
                    receipt = reconcile_submission(conn, request, lane=policy.submission,
                        producer_run_id=context["run_id"], claim_lock=context["claim_lock"],
                        limits=policy.limits, now=int(time()))
                logger.info("Recovered native producer handoff without resubmitting")
                return receipt
            except Exception as recovery_error:
                logger.warning("Bound submission recovery stopped (%s)",
                               type(recovery_error).__name__)
        raise
