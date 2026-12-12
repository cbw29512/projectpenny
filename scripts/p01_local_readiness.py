"""Owner-only P01 local QC readiness checks; no task or model mutation."""
from dataclasses import asdict
import logging

logger = logging.getLogger(__name__)


def verify_local_review(policy, *, expected, request, residency):
    """Constructing a SemanticAdapter alone does not verify Ollama readiness."""
    try:
        if ((policy.submission.contract_id,policy.submission.contract_version)
                != ("p01-web-source-baseline","2")
                or policy.remote is not None
                or policy.submission.producer_profile != "penny"
                or policy.review.reviewer_profile != "qc"
                or policy.review.worker_id != "qc"
                or asdict(policy.review_policy.model) != expected
                or not policy.review_policy.semantic_map):
            raise ValueError("P01 requires the exact qualified local QC policy")
        cfg = policy.review_policy.model
        rows = request("/api/ps",timeout=10,max_response_bytes=cfg.max_response_bytes)["models"]
        residency(cfg, rows, exclusive=True)
        return {"reviewer_profile":"qc","worker_id":"qc","remote_route":False,
                "model":cfg.model,"model_digest":cfg.model_digest,"context":cfg.context,
                "exclusive_residency":True}
    except Exception as exc:
        logger.warning("P01 local reviewer readiness refused (%s)",type(exc).__name__)
        raise


def local_ready(policy):
    # The migration and release gate share the same qualified configuration.
    from migrate_p01_local_qc import LOCAL
    from penny.qc.ollama_transport import local_request
    from penny.qc.semantic_adapter import validate_residency
    return verify_local_review(policy,expected=LOCAL,request=local_request,
                               residency=validate_residency)


def check_held_card(conn, task, task_id):
    """Do not admit a stale claim or another unheld business card."""
    if (task.status != "blocked" or task.assignee != "penny"
            or task.current_run_id is not None or task.claim_lock):
        raise ValueError("P01 is not an idle held producer card")
    if conn.execute("SELECT 1 FROM tasks WHERE id<>? AND status NOT IN ('blocked','done','archived') LIMIT 1",
                    (task_id,)).fetchone():
        raise ValueError("Another business card is not held")


def check_producer_resume(conn, kb, task_id):
    """Use the pinned Hermes unblock predicates, never guess its landing lane."""
    try:
        # A blocked review resumes in review even when the old assignee is
        # Penny. Reject that legacy self-review instead of resetting retries.
        if kb._resume_status_from_events(conn, task_id) != "ready":
            raise ValueError("Blocked review requires explicit review reconciliation")
        if kb._landing_status_after_parents(conn, task_id) != "ready":
            raise ValueError("P01 has unfinished native dependencies")
    except Exception as exc:
        logger.warning("P01 producer resume refused (%s)", type(exc).__name__)
        raise


def preflight(policy, kb, *, snapshot):
    """Inspect the exact native state and resident model without unblocking."""
    from contextlib import closing
    from pathlib import Path
    import sqlite3
    from hermes_cli.gateway import find_gateway_pids
    from hermes_cli.kanban_db_dispatch import _worker_alive
    from install_bound_held import check_boards
    from penny.qc.macbook_admission import DispatchAdmission
    try:
        if len(set(find_gateway_pids(all_profiles=True))) != 1:
            raise ValueError("Expected one existing gateway")
        check_boards(Path.home()/".hermes", _worker_alive)
        with closing(sqlite3.connect(Path(policy.db).as_uri()+"?mode=ro",uri=True,timeout=5)) as conn:
            conn.row_factory=sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            task=snapshot(conn,policy,kb)
            check_held_card(conn,task,task.id)
            check_producer_resume(conn,kb,task.id)
            if DispatchAdmission(conn).deferred("qc","review"):
                raise ValueError("Shared MacBook worker slot unavailable")
            runs=kb.list_runs(conn,task.id)
            last=max(runs,key=lambda row:row.id,default=None)
            readiness=local_ready(policy)
            return {"schema":"penny.p01-local-readiness/v1","task_id":task.id,
                    "status":task.status,"current_run_id":task.current_run_id,
                    "last_run_id":last.id if last else None,
                    "last_run_profile":last.profile if last else None,
                    "last_run_outcome":last.outcome if last else None,
                    "shared_slot_available":True,"native_resume_phase":"ready",**readiness,
                    "task_released":False,"production_authorized":False}
    except Exception as exc:
        logger.warning("P01 held readiness stopped (%s)",type(exc).__name__)
        raise
