"""Read-only card evidence; embedded in the existing pinned MacBook SSH probe."""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def card_evidence(conn, card, now, *, kb, load, reconcile):
    """Never infer PASS/FAIL from status alone; export no policy or reason text."""
    receipt = "unverified" if card["status"] == "done" else "not_applicable"
    result = {"receipt":receipt,"input_requested":False}
    try:
        task=kb.get_task(conn,card["id"])
        if task is None or task.status!=card["status"] or task.assignee!=card["assignee"]:
            return result
        # Native needs_input is a request for input, not necessarily for Chris.
        result["input_requested"]=(task.status in ("blocked","triage") and
                                   task.block_kind=="needs_input")
        if task.status not in ("done","ready","todo") or task.current_run_id is not None:
            return result
        runs=kb.list_runs(conn,card["id"])
        run=max(runs,key=lambda r:r.id,default=None)
        expected="completed" if task.status=="done" else "changes_requested"
        if run is None or run.ended_at is None or run.outcome!=expected:
            return result
        if len(runs)>200:
            return result
        policy=load(card["id"])
        if (Path(policy.db)!=Path(conn.execute("PRAGMA database_list").fetchone()[2])
                or run.profile!=policy.review.reviewer_profile):
            return result
        proof=reconcile(conn,card["id"],submission_lane=policy.submission,
            review_lane=policy.review,reviewer_run_id=run.id,receipt_root=policy.receipt_root,
            good_root=policy.good_root,limits=policy.limits,now=now,read_only=True)
        verdict="pass" if expected=="completed" else "fail"
        if (proof.get("status")=="reconciled" and proof.get("native_mutation") is False
                and proof.get("reviewer_run_id")==run.id and proof.get("task_id")==card["id"]
                and proof.get("verdict")==verdict):
            result["receipt"]=verdict
        return result
    except Exception as exc:
        logger.warning("Card evidence unavailable (%s)",type(exc).__name__)
        return result
