"""Bridge the existing Hermes bound worker to the approved native QC lane."""
import logging
import os
from pathlib import Path
from time import time

from . import hermes_review
from .bound_runtime_policy import load_policy
from .hermes_submission import submit_for_review
from .native_manifest import build_request
from .p01_review_worker import execute_p01_review
from .review_recovery import reconcile_review
from .semantic_adapter import SemanticAdapter

logger = logging.getLogger(__name__)


def _live(context):
    from agent.kanban_turn_recovery import worker_claim_is_live
    return worker_claim_is_live(task_id=context['task_id'], db_path=context['db'],
        run_id=str(context['run_id']), claim_lock=context['claim_lock'], verify_pid=False)


def _claim(conn, context, policy, *, phase, profile):
    kb = hermes_review._kernel()
    if (context["board"] != policy.submission.board or context["db"] != policy.db
            or context["workspace"] != policy.submission.workspace
            or context["profile"] != profile or type(context["run_id"]) is not int):
        raise ValueError("Bound worker differs from deployment policy")
    task = kb.get_task(conn, context["task_id"])
    if (task is None or task.status != "running" or task.current_run_id != context["run_id"]
            or task.claim_lock != context["claim_lock"] or not task.claim_lock
            or task.assignee != profile or task.workspace_path != context["workspace"]):
        raise ValueError("Stale or foreign bound worker")
    events = [e for e in kb.list_events(conn, task.id) if e.run_id == context["run_id"]]
    claims = [e for e in events if e.kind == "claimed"]
    if not claims or claims[-1].payload.get("source_status", "ready") != phase:
        raise ValueError("Unexpected bound worker phase")
    bound = [e for e in events if e.kind == "worker_bound"]
    if (not bound or bound[-1].id <= claims[-1].id
            or bound[-1].payload.get("pid") != os.getpid()
            or bound[-1].payload.get("claim_lock") != context["claim_lock"]
            or not _live(context)):
        raise ValueError("Missing live gateway worker binding")


def submit_bound_producer(context):
    """Called only from the trusted native worker tool handler.

    The caller verifies the live claim and owned task; no agent-selected
    reviewer, metadata, artifact paths, contract or approval is consumed.
    """
    try:
        from hermes_cli.kanban_db_connect import connect_closing
        policy = load_policy(context["task_id"])
        with connect_closing(Path(policy.db)) as conn:
            _claim(conn, context, policy, phase="ready", profile="penny")
            now = int(time())
            request = build_request(context["task_id"], context["run_id"],
                lane=policy.submission, artifact_kinds=policy.artifact_kinds,
                limits=policy.limits, now=now)
            _claim(conn, context, policy, phase="ready", profile="penny")
            return submit_for_review(conn, request, lane=policy.submission,
                producer_run_id=context["run_id"], limits=policy.limits, now=now)
    except Exception as exc:
        logger.warning("Bound producer submission refused (%s)", type(exc).__name__)
        raise


def _review_with_recovery(context, policy, connect):
    """Execute once, then recover only a provable terminal receipt on failure."""
    authenticated = False
    try:
        with connect(Path(policy.db)) as conn:
            _claim(conn, context, policy, phase="review", profile=policy.review.reviewer_profile)
            # Recovery is only available to the already authenticated bound run.
            authenticated = True
            adapter = (SemanticAdapter(policy.review_policy.model)
                       if policy.review_policy.semantic_map else None)
            return execute_p01_review(conn, context["task_id"],
                submission_lane=policy.submission, review_lane=policy.review,
                reviewer_run_id=context["run_id"], policy=policy.review_policy,
                reference=policy.reference, limits=policy.limits, log_root=policy.log_root,
                receipt_root=policy.receipt_root, good_root=policy.good_root, adapter=adapter)
    except Exception:
        if authenticated:
            try:
                # Use a fresh connection after the failed execution connection
                # closes. Never treat its uncommitted state as durable proof.
                # The existing reconciler verifies the exact intent, native
                # terminal event and (on pass) promoted artifact bytes.
                with connect(Path(policy.db)) as conn:
                    recovered = reconcile_review(conn, context["task_id"],
                        submission_lane=policy.submission, review_lane=policy.review,
                        reviewer_run_id=context["run_id"], receipt_root=policy.receipt_root,
                        good_root=policy.good_root, limits=policy.limits, now=int(time()))
                if (recovered.get("status") == "reconciled"
                        and recovered.get("native_mutation") is False):
                    logger.info("Recovered native review receipt without repeating transition")
                    return recovered
                logger.warning("Native review intent remains unresolved")
            except Exception as recovery_error:
                logger.warning("Bound review receipt recovery stopped (%s)",
                               type(recovery_error).__name__)
        # Preserve the original failure for native retry accounting. A pending
        # or missing intent is not authorization to repeat a state transition.
        raise


def run_bound_review(context):
    """Called from the gateway's authenticated bound review frame.

    No model conversation is started for this business review. The existing
    QC worker performs checks and invokes the fenced finalizer. An uncertain
    terminal result is reconciled once, never replayed. Hermes owns retries.
    """
    try:
        from hermes_cli.kanban_db_connect import connect_closing
        policy = load_policy(context["task_id"])
        return _review_with_recovery(context, policy, connect_closing)
    except Exception as exc:
        logger.warning("Bound independent review stopped (%s)", type(exc).__name__)
        raise


def bound_review_phase(context):
    """Preflight every business worker before it can enter a model turn.

    A legacy self-review assignment or missing policy is not allowed to
    fall through to a conversation. Nonbusiness boards never call this.
    """
    try:
        from hermes_cli.kanban_db_connect import connect_closing
        policy = load_policy(context["task_id"])
        profile = context["profile"]
        if profile == policy.submission.producer_profile:
            phase = "ready"
        elif profile == policy.review.reviewer_profile:
            phase = "review"
        else:
            raise ValueError("Unapproved business worker profile")
        with connect_closing(Path(policy.db)) as conn:
            _claim(conn, context, policy, phase=phase, profile=profile)
        return phase == "review"
    except Exception as exc:
        logger.warning("Bound business preflight refused (%s)", type(exc).__name__)
        raise
