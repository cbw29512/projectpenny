"""Record the existing calculator suite in the native independent review receipt."""
from hashlib import sha256
import logging
from time import time

from . import hermes_review
from .calculator_suite import SUITE_SHA256
from .calculator_suite_execution import execute_suite
from .common import canonical_bytes, canonical_sha256
from .hermes_review_intake import load_native_review
from .p01_execution_log import verify_check_log
from .private_record import persist_private_record

logger = logging.getLogger(__name__)
CHECK = "calculator-existing-node-suite"


def run_native_suite(conn, task_id, *, submission_lane, review_lane, reviewer_run_id,
                     limits, log_root, runner=execute_suite):
    """Bind the test result to the exact archived package and current QC claim."""
    try:
        now=int(time())
        request,artifacts=load_native_review(conn,task_id,submission_lane=submission_lane,
            review_lane=review_lane,reviewer_run_id=reviewer_run_id,limits=limits,now=now)
        kb=hermes_review._kernel()
        snapshot,started=hermes_review._snapshot(kb,conn,request,review_lane,reviewer_run_id)
        if now<started:
            raise ValueError("Invalid native regression execution interval")
        suite_hash=sha256(artifacts["test.js"]).hexdigest()
        if suite_hash!=SUITE_SHA256:
            report={"status":"failed","reason":"Existing approved test suite was changed",
                    "suite_sha256":suite_hash,"approved_suite_sha256":SUITE_SHA256}
            summary="Restore the original approved test.js; do not replace existing regression cases."
        else:
            report=runner(artifacts)
            if report["status"] not in ("passed","failed"):
                raise ValueError("Regression execution did not return a complete verdict")
            report={**report,"suite_sha256":suite_hash,
                    "html_sha256":sha256(artifacts["index.html"]).hexdigest()}
            summary=None if report["status"]=="passed" else (
                "Existing Node suite failed: "+str(report["failed"])+" of 18 cases; "+
                ", ".join(report.get("failed_case_names",[])))
        finished=int(time())
        if finished<now:
            raise ValueError("Regression execution clock moved backward")
        identity={"review_id":request["review_id"],"task_id":task_id,
                  "revision":request["submission"]["revision"],
                  "manifest_sha256":request["submission"]["manifest_sha256"],
                  "check_id":CHECK}
        log={"schema":"penny.calculator-node-execution-log/v1",**identity,
             "request_sha256":canonical_sha256(request),"reviewer_run_id":reviewer_run_id,
             "finished_at":finished,"report":report}
        raw=canonical_bytes(log)
        if len(raw)>limits.max_payload_bytes:
            raise ValueError("Regression execution evidence exceeds bound")
        key=sha256(raw).hexdigest()
        persist_private_record(log_root,key,raw)
        if hermes_review._snapshot(kb,conn,request,review_lane,reviewer_run_id)[0]!=snapshot:
            raise ValueError("Native review changed during regression execution")
        record={**identity,"status":report["status"],"log_sha256":key,"finished_at":finished}
        verify_check_log(log_root,record,report,request,reviewer_run_id=reviewer_run_id,limits=limits)
        return record,report,summary[:limits.max_text_chars] if summary else None
    except Exception as exc:
        logger.warning("Native calculator regression stopped (%s)",type(exc).__name__)
        raise
