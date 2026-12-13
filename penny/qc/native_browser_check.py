"""Native browser check evidence collection, with an explicit trusted runner boundary.

The runner is injected by installed runtime code, never selected from a card,
model output or diagnostic file. No production route is registered here.
"""
from hashlib import sha256
import logging
from time import time

from . import hermes_review
from .archived_browser_comparison import compare_archived_trial, CHECK_MODES
from .common import canonical_bytes, canonical_sha256
from .hermes_review_intake import load_native_review
from .private_record import persist_private_record
from .p01_execution_log import verify_check_log

logger=logging.getLogger(__name__)


def run_native_browser_check(conn, task_id, *, submission_lane, review_lane,
        reviewer_run_id, path, check_id, limits, log_root, trusted_runner):
    """Run archived bytes through a trusted caller-owned execution boundary.

    Caller MUST establish OS isolation and authenticate the installed runner
    before invoking this function. A diagnostic JSON file is not a runner.
    """
    try:
        if check_id not in CHECK_MODES or not callable(trusted_runner):
            raise ValueError("Approved browser executor required")
        now=int(time())
        request,artifacts=load_native_review(conn,task_id,
            submission_lane=submission_lane,review_lane=review_lane,
            reviewer_run_id=reviewer_run_id,limits=limits,now=now)
        kb=hermes_review._kernel()
        snapshot,started=hermes_review._snapshot(kb,conn,request,review_lane,reviewer_run_id)
        if now<started or path not in submission_lane.approved_paths or path not in artifacts:
            raise ValueError("Invalid native browser execution scope")
        raw=artifacts[path]
        if type(raw) is not bytes or not 0<len(raw)<=min(256*1024,limits.max_file_bytes):
            raise ValueError("Invalid archived browser candidate")
        # Only the candidate bytes and fixed mode cross the runner boundary.
        trial=trusted_runner(raw,mode=CHECK_MODES[check_id])
        report=compare_archived_trial(request,dict(artifacts),path=path,
            check_id=check_id,trial=trial,limits=limits)
        finished=int(time())
        if finished<now:
            raise ValueError("Browser execution clock moved backward")
        identity={"review_id":request["review_id"],"task_id":task_id,
            "revision":request["submission"]["revision"],
            "manifest_sha256":request["submission"]["manifest_sha256"],"check_id":check_id}
        # Preserve raw observations, not just the runner's claimed verdict.
        report={**report,"trial":trial}
        log={"schema":"penny.browser-execution-log/v1",**identity,
             "request_sha256":canonical_sha256(request),"reviewer_run_id":reviewer_run_id,
             "finished_at":finished,"report":report}
        encoded=canonical_bytes(log)
        if len(encoded)>limits.max_payload_bytes:
            raise ValueError("Browser execution log exceeds approved bound")
        log_hash=sha256(encoded).hexdigest()
        persist_private_record(log_root,log_hash,encoded)
        if hermes_review._snapshot(kb,conn,request,review_lane,reviewer_run_id)[0]!=snapshot:
            raise ValueError("Native review changed during browser execution")
        record={**identity,"status":report["status"],"log_sha256":log_hash,"finished_at":finished}
        verify_check_log(log_root,record,report,request,
                         reviewer_run_id=reviewer_run_id,limits=limits)
        summary=None
        if report["status"]=="failed":
            rows=report["comparison"].get("cases",report["comparison"].get("viewports",[]))
            finding=next(f for row in rows for f in row["findings"])
            summary=("Browser check: "+str(finding.get("code","comparison-failed")))[:limits.max_text_chars]
        return record,report,summary
    except Exception as exc:
        logger.warning("Native browser evidence collection stopped (%s)",type(exc).__name__)
        raise
