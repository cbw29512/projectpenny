"""Trusted QC worker for narrow, independently pinned proposal source review."""
from hashlib import sha256
import logging
from pathlib import Path
from time import time

from penny.qc.common import canonical_bytes, canonical_sha256
from penny.runtime.bound_company import run_bound_company
from penny.runtime.bound_proposal_inputs import read_bound_inputs
from penny.runtime.native_proposal_history import profile
from penny.runtime.proposal_qc_receipt import issue_qc_receipt
from penny.runtime.proposal_source_review import inspect_sources, require_fresh_sources

logger = logging.getLogger(__name__)


def run_proposal_review(context,policy,*,connect=None,clock=time):
    try:
        lane=policy.lane
        if context["profile"]!=profile(lane,"qc") or policy.source_review is None:
            raise ValueError("Protected independent source review required")
        if connect is None:
            from hermes_cli.kanban_db_connect import connect_closing
            connect=connect_closing
        with connect(Path(lane.db)) as conn:
            inputs=read_bound_inputs(conn,lane,context,archive_root=policy.archive_root,now=int(clock()))
        # No model verdict, arbitrary network retrieval, or caller-selected source.
        report=inspect_sources(policy.source_review,inputs.revision,inputs.research_evidence,
                               now=int(clock()))
        report["research_message_sha256"]=inputs.research_message_sha256
        action="verify" if report["status"]=="passed" else "request_changes"
        raw=canonical_bytes(report)
        message={"message_id":canonical_sha256({"task":lane.task_id,"run":context["run_id"],
                   "role":"qc","action":action}),"task_id":lane.task_id,
                 "run_id":str(context["run_id"]),"proposal_id":lane.proposal_id,
                 "sender":"qc","recipient":"penny" if action=="verify" else "research",
                 "action":action,"revision_sha256":inputs.revision_sha256,
                 "previous_revision_sha256":None,"evidence_sha256":sha256(raw).hexdigest(),
                 "authority_ref":lane.authority_ref}
        # Recheck native provenance immediately before issuing the receipt.
        with connect(Path(lane.db)) as conn:
            if read_bound_inputs(conn,lane,context,archive_root=policy.archive_root,
                                 now=int(clock()))!=inputs:
                raise ValueError("Research inputs changed during independent review")
        cfg=policy.source_review
        issued_at=int(clock())
        # A new receipt must not make expired source evidence look current.
        require_fresh_sources(cfg, now=issued_at)
        receipt=issue_qc_receipt(lane,message,raw,key=cfg.key,now=issued_at)
        return run_bound_company(context,lane,message,archive_root=policy.archive_root,
            evidence=raw,qc_receipt=receipt,qc_key=cfg.key,max_qc_age=cfg.max_receipt_age,
            connect=connect,clock=clock)
    except Exception as exc:
        logger.warning("Bound proposal review stopped (%s)",type(exc).__name__)
        raise
