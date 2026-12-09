"""Owner-side P01 release/readback using the installed native state machine.

Invoked over the existing owner SSH channel. No task is created, force
transitioned, or re-released automatically. No credentials leave this host.
"""
from contextlib import closing
import json
import logging
from pathlib import Path
import sqlite3
import sys
from time import time

logger = logging.getLogger(__name__)
TASK = "t_15b3dc44"


def snapshot(conn, policy, kb):
    task = kb.get_task(conn,TASK)
    if task is None or task.workspace_path != policy.submission.workspace:
        raise ValueError("P01 task identity differs from installed policy")
    return task


def status(policy, kb):
    from penny.qc.review_recovery import reconcile_review
    db = Path(policy.db)
    with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=5)) as conn:
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        task=snapshot(conn,policy,kb)
        row={"task_id":TASK,"status":task.status,"assignee":task.assignee,
             "current_run_id":task.current_run_id,"verified_pass":False}
        if task.status=="done":
            # Only the existing receipt/Good verifier may certify acceptance.
            runs=kb.list_runs(conn,TASK)
            events=kb.list_events(conn,TASK)
            terminal=[e for e in events if e.kind=="completed"]
            if len(terminal)>0:
                event=max(terminal,key=lambda e:e.id)
                run=next((r for r in runs if r.id==event.run_id),None)
                if run is not None and run.profile==policy.review.reviewer_profile:
                    proof=reconcile_review(conn,TASK,submission_lane=policy.submission,
                        review_lane=policy.review,reviewer_run_id=run.id,
                        receipt_root=policy.receipt_root,good_root=policy.good_root,
                        limits=policy.limits,now=int(time()),read_only=True)
                    row["verified_pass"]=(proof["status"]=="reconciled"
                        and proof["native_mutation"] is False and proof["verdict"]=="pass")
                    row["receipt_sha256"]=proof["receipt_sha256"]
                    row["review_run_id"]=run.id
        conn.rollback()
        return row


def release(policy,kb):
    from hermes_cli.kanban_db_connect import connect_closing
    from penny.qc.bound_remote_review import open_review_adapter
    if (policy.submission.contract_id,policy.submission.contract_version)!=("p01-web-source-baseline","2"):
        raise ValueError("Unexpected P01 scope")
    # Authenticate the commissioned review route before any task mutation.
    with open_review_adapter(policy):
        pass
    with connect_closing(Path(policy.db)) as conn:
        task=snapshot(conn,policy,kb)
        if task.status!="blocked" or task.assignee!="penny" or task.current_run_id is not None:
            raise ValueError("P01 is not in the initial held producer state")
        if conn.execute("SELECT 1 FROM tasks WHERE id<>? AND status NOT IN ('blocked','done','archived') LIMIT 1",(TASK,)).fetchone():
            raise ValueError("Another business card is not held")
        # Use the existing native transition, not direct SQL or a new dispatcher.
        if kb.unblock_task(conn,TASK) is not True:
            raise RuntimeError("Native unblock refused")
    return status(policy,kb)


def reopen_legacy_review(policy,kb):
    """Repair the observed old Penny-owned review, never a live QC claim."""
    from hermes_cli.kanban_db_connect import connect_closing
    from penny.qc.bound_remote_review import open_review_adapter
    if (policy.submission.contract_id,policy.submission.contract_version)!=("p01-web-source-baseline","2"):
        raise ValueError("Unexpected P01 scope")
    with open_review_adapter(policy):
        pass
    with connect_closing(Path(policy.db)) as conn:
        task=snapshot(conn,policy,kb)
        if (task.status!="review" or task.assignee!="penny"
                or task.current_run_id is not None or task.claim_lock):
            raise ValueError("Observed legacy review no longer idle; read state before repairing")
        if policy.review.reviewer_profile=="penny":
            raise ValueError("Independent reviewer policy missing")
        events=kb.list_events(conn,TASK)
        handoffs=[e for e in events if e.kind=="review_requested"]
        if handoffs:
            last=handoffs[-1]
            producer=next((r for r in kb.list_runs(conn,TASK) if r.id==last.run_id),None)
            if (last.payload.get("implementer") not in (None,"penny")
                    or last.payload.get("reviewer")==policy.review.reviewer_profile
                    or (producer and isinstance(producer.metadata,dict)
                        and producer.metadata.get("penny_review_request_sha256"))):
                raise ValueError("Review may have a valid independent submission; refuse reopen")
        if not kb.reopen_review_task(conn,TASK):
            raise RuntimeError("Native legacy review reopen refused")
    return status(policy,kb)


def recover_run18(policy,kb):
    """One explicit recovery of the observed failed legacy review, not a retry loop."""
    import os
    import subprocess
    from time import sleep
    from hermes_cli.kanban_db_connect import connect_closing
    from hermes_cli.gateway import find_gateway_pids
    from hermes_cli.kanban_db_dispatch import _worker_alive
    from penny.qc.bound_remote_review import open_review_adapter
    if (policy.submission.contract_id,policy.submission.contract_version)!=("p01-web-source-baseline","2"):
        raise ValueError("Unexpected P01 scope")
    home=Path.home()
    cli=home/".local/bin/hermes"
    def check():
        with connect_closing(Path(policy.db)) as conn:
            task=snapshot(conn,policy,kb)
            runs=kb.list_runs(conn,TASK)
            run=next((r for r in runs if r.id==18),None)
            events=kb.list_events(conn,TASK)
            claims=[e for e in events if e.run_id==18 and e.kind=="claimed"]
            if (task.status!="blocked" or task.assignee!="penny"
                    or task.current_run_id is not None or task.claim_lock
                    or run is None or run.profile!="penny" or run.ended_at is None
                    or run.outcome in (None,"completed","review_requested")
                    or any(r.id>18 for r in runs)
                    or len(claims)!=1 or claims[0].payload.get("source_status")!="review"):
                raise ValueError("Run 18 is not the observed terminal legacy review")
            for event in events:
                if event.kind=="review_requested":
                    producer=next((r for r in runs if r.id==event.run_id),None)
                    if (event.payload.get("implementer") not in (None,"penny")
                            or event.payload.get("reviewer")==policy.review.reviewer_profile
                            or (producer and isinstance(producer.metadata,dict)
                                and producer.metadata.get("penny_review_request_sha256"))):
                        raise ValueError("Independent review history requires reconciliation")
            if conn.execute("SELECT 1 FROM tasks WHERE id<>? AND status NOT IN ('blocked','done','archived') LIMIT 1",(TASK,)).fetchone():
                raise ValueError("Another business card is not held")
            logger.info("Verified failed legacy review run 18: outcome=%s",run.outcome)
        root=home/".hermes"
        boards=list((root/"kanban/boards").glob("*/kanban.db"))
        if (root/"kanban.db").exists():
            boards.append(root/"kanban.db")
        for db in boards:
            with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
                if conn.execute("SELECT 1 FROM tasks WHERE status='running' OR current_run_id IS NOT NULL LIMIT 1").fetchone():
                    raise ValueError("Other native claims active")
                for pid,started in conn.execute("SELECT worker_pid,worker_started_at FROM task_runs WHERE worker_pid IS NOT NULL"):
                    if _worker_alive(pid,started):
                        raise ValueError("Native worker still alive")
    def pids():
        return set(find_gateway_pids(all_profiles=True))
    def gateway(action):
        subprocess.run([str(cli),"-p","default","gateway",action],
                       stdin=subprocess.DEVNULL,stdout=sys.stderr,check=True,timeout=150)
        for _ in range(40):
            if len(pids())==(1 if action=="start" else 0):
                return
            sleep(0.5)
        raise RuntimeError("Gateway did not reach requested state")
    with open_review_adapter(policy):
        pass
    check()
    if len(pids())!=1:
        raise ValueError("Expected single existing gateway")
    gateway("stop")
    try:
        check()
        with connect_closing(Path(policy.db)) as conn:
            if pids():
                raise ValueError("Gateway restarted during recovery")
            if not kb.unblock_task(conn,TASK):
                raise RuntimeError("Native unblock refused")
            task=snapshot(conn,policy,kb)
            if task.status=="review":
                if not kb.reopen_review_task(conn,TASK):
                    raise RuntimeError("Native review reopen refused")
            task=snapshot(conn,policy,kb)
            if task.status!="ready" or task.assignee!="penny" or task.current_run_id is not None:
                raise ValueError("Native recovery did not land in producer-ready state")
        logger.info("Run 18 history preserved; P01 producer-ready")
    except Exception:
        logger.error("Recovery uncertain; gateway remains stopped for reconciliation")
        raise
    gateway("start")
    return status(policy,kb)


def main():
    try:
        if sys.platform!="darwin" or sys.argv[1:] not in (["release"],["status"],["reopen-legacy-review"],["recover-run18"]):
            raise ValueError("MacBook owner release or status only")
        home=Path.home().resolve(strict=True)
        sys.path.insert(0,str(home/".hermes/hermes-agent"))
        from hermes_cli import kanban_db as kb
        from penny.qc.bound_runtime_policy import load_policy
        policy=load_policy(TASK)
        operation={"release":release,"status":status,"reopen-legacy-review":reopen_legacy_review,"recover-run18":recover_run18}[sys.argv[1]]
        row=operation(policy,kb)
        print(json.dumps(row,sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Native P01 owner operation stopped (%s): %s",
                     type(exc).__name__,str(exc)[:300])
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
