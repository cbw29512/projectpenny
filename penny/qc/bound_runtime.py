"""Bridge the existing Hermes bound worker to the approved native QC lane."""
import logging
from pathlib import Path
from time import time

from .bound_runtime_policy import load_policy
from .hermes_submission import submit_for_review
from .native_manifest import build_request
from .p01_review_worker import execute_p01_review
from .semantic_adapter import SemanticAdapter

logger = logging.getLogger(__name__)


def _claim(conn, context, policy, *, phase, profile):
    from hermes_cli import kanban_db as kb
    if (context["board"] != policy.submission.board or context["db"] != policy.db
            or context["workspace"] != policy.submission.workspace
            or context["profile"] != profile or type(context["run_id"]) is not int):
        raise ValueError("Bound worker differs from deployment policy")
    task = kb.get_task(conn, context["task_id"])
    if (task is None or task.status != "running" or task.current_run_id != context["run_id"]
            or task.claim_lock != context["claim_lock"] or not task.claim_lock
            or task.assignee != profile or task.workspace_path != context["workspace"]):
        raise ValueError("Stale or foreign bound worker")
    claims = [e for e in kb.list_events(conn, task.id)
              if e.kind == "claimed" and e.run_id == context["run_id"]]
    if not claims or claims[-1].payload.get("source_status") != phase:
        raise ValueError("Unexpected bound worker phase")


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
            return submit_for_review(conn, request, lane=policy.submission,
                producer_run_id=context["run_id"], limits=policy.limits, now=now)
    except Exception as exc:
        logger.warning("Bound producer submission refused (%s)", type(exc).__name__)
        raise


def run_bound_review(context):
    """Called from the gateway's authenticated bound review frame.

    No model conversation is started for this business review. The existing
    QC worker performs the checks and invokes the native fenced finalizer.
    Missing policy/check coverage fails closed; Hermes owns retry accounting.
    """
    try:
        from hermes_cli.kanban_db_connect import connect_closing
        policy = load_policy(context["task_id"])
        with connect_closing(Path(policy.db)) as conn:
            _claim(conn, context, policy, phase="review", profile=policy.review.reviewer_profile)
            adapter = (SemanticAdapter(policy.review_policy.model)
                       if policy.review_policy.semantic_map else None)
            return execute_p01_review(conn, context["task_id"],
                submission_lane=policy.submission, review_lane=policy.review,
                reviewer_run_id=context["run_id"], policy=policy.review_policy,
                reference=policy.reference, limits=policy.limits, log_root=policy.log_root,
                receipt_root=policy.receipt_root, good_root=policy.good_root, adapter=adapter)
    except Exception as exc:
        logger.warning("Bound independent review stopped (%s)", type(exc).__name__)
        raise
