"""Owner-only readback of exact independently accepted Good artifacts.

No task state mutations, credentials, protected logs, or producer workspace reads.
Only an explicit verified delivery acknowledgement can append a notification event.
Only the actual latest completed independent product review is eligible.
"""
import argparse
import base64
from contextlib import closing
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import sys
from time import time

logger=logging.getLogger(__name__)
MAX_BUNDLE=32*1024*1024


def accepted_bundle(conn,task_id,policy,kb,*,reconcile,load,capture,now):
    try:
        task=kb.get_task(conn,task_id)
        if (task is None or task.status!="done" or task.current_run_id is not None
                or task.workspace_path!=policy.submission.workspace):
            raise ValueError("Task is not an accepted terminal product")
        runs=kb.list_runs(conn,task_id)
        run=max(runs,key=lambda item:item.id,default=None)
        if (run is None or run.ended_at is None or run.profile!=policy.review.reviewer_profile
                or run.outcome!="completed" or type(run.metadata) is not dict):
            raise ValueError("Latest native run is not an independent completion")
        proof=reconcile(conn,task_id,submission_lane=policy.submission,
            review_lane=policy.review,reviewer_run_id=run.id,receipt_root=policy.receipt_root,
            good_root=policy.good_root,limits=policy.limits,now=now,read_only=True)
        if (proof.get("status"),proof.get("native_mutation"),proof.get("verdict"),
                proof.get("task_id"),proof.get("reviewer_run_id"))!=(
                "reconciled",False,"pass",task_id,run.id):
            raise ValueError("Missing verified independent receipt")
        request_hash=run.metadata["penny_review_request_sha256"]
        if not re.fullmatch(r"[a-f0-9]{64}",request_hash):
            raise ValueError("Invalid accepted request identity")
        request,_=load(policy.submission.archive_root,request_hash,limits=policy.limits,now=now)
        artifacts=capture(request,approved_workspace=str(Path(policy.good_root)/request_hash),
            approved_paths=policy.submission.approved_paths,limits=policy.limits,now=now)
        if set(artifacts)!=set(policy.submission.approved_paths):
            raise ValueError("Approved product inventory differs")
        # Reconcile again after capture, so only the accepted exact revision leaves.
        if reconcile(conn,task_id,submission_lane=policy.submission,review_lane=policy.review,
            reviewer_run_id=run.id,receipt_root=policy.receipt_root,good_root=policy.good_root,
            limits=policy.limits,now=now,read_only=True)!=proof:
            raise ValueError("Acceptance changed during export")
        return {"schema":"penny.owner-good-export/v1","task_id":task_id,
            "request_sha256":request_hash,"receipt_sha256":proof["receipt_sha256"],
            "review_run_id":run.id,"revision":proof["revision"],"files":[
                {"path":path,"sha256":sha256(raw).hexdigest(),"size_bytes":len(raw),
                 "base64":base64.b64encode(raw).decode("ascii")}
                for path,raw in sorted(artifacts.items())]}
    except Exception:
        logger.exception("Verified product export refused")
        raise


def export_ready(conn, task_id, *, kb, load_policy, bundle, db, if_ready):
    """Separate unfinished work from broken acceptance evidence.

    Called within the same read-only SQLite snapshot as the existing exporter.
    An absent card or inconsistent done state is an error, not a pending result.
    """
    try:
        task = kb.get_task(conn, task_id)
        if task is None:
            raise ValueError("Approved delivery task is missing")
        if task.status != "done":
            if not if_ready or task.status not in (
                    "blocked", "ready", "running", "review", "triage", "todo", "archived"):
                raise ValueError("Task is not an accepted terminal product")
            return {"schema":"penny.owner-good-pending/v1", "task_id":task_id}
        policy = load_policy(task_id)
        if Path(policy.db) != db:
            raise ValueError("Policy differs from approved delivery board")
        return bundle(conn, task_id, policy)
    except Exception as exc:
        logger.warning("Accepted delivery eligibility refused (%s)", type(exc).__name__)
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id",required=True)
    parser.add_argument("--if-ready",action="store_true",
                        help="Return a pending record for unfinished approved work")
    parser.add_argument("--record-delivery",action="store_true",
                        help="Record exact verified owner NAS readback")
    args=parser.parse_args()
    try:
        if sys.platform!="darwin" or not re.fullmatch(r"t_[a-f0-9]{8}",args.task_id):
            raise ValueError("MacBook owner task export only")
        home = Path.home()/".hermes"
        live = home/"hermes-agent"
        os.environ["HERMES_HOME"] = str(home)
        sys.path.insert(0,str(live))
        # Only acknowledgement needs the default owner mail configuration.
        # Load before opening the native write transaction, never for plain export.
        if args.record_delivery:
            from hermes_cli.env_loader import load_hermes_dotenv
            load_hermes_dotenv(hermes_home=home, project_env=live/".env",
                               load_external_secrets=False)
        from hermes_cli import kanban_db as kb
        from penny.qc.bound_runtime_policy import load_policy
        from penny.qc.review_recovery import reconcile_review
        from penny.qc.submission_archive import load_submission
        from penny.qc.workspace_capture import capture_artifacts
        from penny.qc.nas_delivery_event import publish
        from hermes_cli import kanban_db_notify as notify
        from gateway.config import Platform, load_gateway_config
        from penny.qc.ollama_transport import strict_json
        db=Path.home()/".hermes/kanban/boards/penny-business/kanban.db"
        if db.resolve(strict=True)!=db or not db.is_file():
            raise ValueError("Expected existing native business board")
        if args.record_delivery and args.if_ready:
            raise ValueError("Delivery acknowledgement requires accepted terminal state")
        ack=None
        if args.record_delivery:
            raw=sys.stdin.buffer.read(4097)
            if not 0<len(raw)<=4096:
                raise ValueError("Invalid bounded delivery acknowledgement")
            ack=strict_json(raw)
        mode="rw" if args.record_delivery else "ro"
        with closing(sqlite3.connect(db.as_uri()+"?mode="+mode,uri=True,timeout=5)) as conn:
            conn.row_factory=sqlite3.Row
            if not args.record_delivery:
                conn.execute("PRAGMA query_only=ON")
            # Serialize acceptance readback and the notification event. A plain
            # export remains read-only; a failed acknowledgement rolls back.
            conn.execute("BEGIN IMMEDIATE" if args.record_delivery else "BEGIN")
            def collect(conn, task_id, policy):
                return accepted_bundle(conn,task_id,policy,kb,reconcile=reconcile_review,
                    load=load_submission,capture=capture_artifacts,now=int(time()))
            bundle=export_ready(conn,args.task_id,kb=kb,load_policy=load_policy,
                                bundle=collect,db=db,if_ready=args.if_ready)
            if args.record_delivery:
                policy=load_policy(args.task_id)
                if Path(policy.db)!=db:
                    raise ValueError("Delivery policy differs")
                cfg=load_gateway_config(strict=True).platforms.get(Platform.EMAIL)
                recipient=(cfg.home_channel.chat_id if cfg and cfg.enabled and cfg.home_channel else None)
                bundle=publish(conn,ack,bundle,policy.receipt_root,kb=kb,
                               subscriptions=notify.list_notify_subs,recipient=recipient)
                conn.commit()
        raw=json.dumps(bundle,ensure_ascii=False,allow_nan=False,sort_keys=True).encode()
        if len(raw)+1>MAX_BUNDLE:
            raise ValueError("Export exceeds owner transfer cap")
        sys.stdout.buffer.write(raw+b"\n")
        return 0
    except Exception:
        logger.exception("Owner Good export stopped")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
