"""Owner-only readback of exact independently accepted Good artifacts.

No scheduler mutations, credentials, protected logs, or producer workspace reads.
Only the actual latest completed independent product review is eligible.
"""
import argparse
import base64
from contextlib import closing
from hashlib import sha256
import json
import logging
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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id",required=True)
    args=parser.parse_args()
    try:
        if sys.platform!="darwin" or not re.fullmatch(r"t_[a-f0-9]{8}",args.task_id):
            raise ValueError("MacBook owner task export only")
        sys.path.insert(0,str(Path.home()/".hermes/hermes-agent"))
        from hermes_cli import kanban_db as kb
        from penny.qc.bound_runtime_policy import load_policy
        from penny.qc.review_recovery import reconcile_review
        from penny.qc.submission_archive import load_submission
        from penny.qc.workspace_capture import capture_artifacts
        policy=load_policy(args.task_id)
        with closing(sqlite3.connect(Path(policy.db).as_uri()+"?mode=ro",uri=True,timeout=5)) as conn:
            conn.row_factory=sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            bundle=accepted_bundle(conn,args.task_id,policy,kb,reconcile=reconcile_review,
                load=load_submission,capture=capture_artifacts,now=int(time()))
        raw=json.dumps(bundle,ensure_ascii=False,allow_nan=False,sort_keys=True).encode()
        if len(raw)>MAX_BUNDLE:
            raise ValueError("Export exceeds owner transfer cap")
        sys.stdout.buffer.write(raw+b"\n")
        return 0
    except Exception:
        logger.exception("Owner Good export stopped")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
