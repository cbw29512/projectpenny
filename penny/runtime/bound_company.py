"""Trusted bound-worker bridge for the existing company native adapters.

The gateway/transport must supply the protected lane and credentials. This is
not a model tool or queue. Hermes continues to own dispatch and retry.
"""
from pathlib import Path
import logging
from time import time
from types import SimpleNamespace

from penny.qc.bound_runtime import _claim
from penny.qc.common import exact_object
from penny.runtime.native_decision import (
    apply_native_decision, reconcile_native_decision, validate_archive_root)
from penny.runtime.native_decision_history import validate_lane
from penny.runtime.native_proposal import apply_native_handoff, reconcile_native_handoff
from penny.runtime.native_proposal_history import profile
from penny.runtime.proposal_evidence import archive_evidence, load_evidence
from penny.runtime.proposal_handoff import FIELDS
from penny.runtime.proposal_qc_receipt import verify_qc_receipt

logger = logging.getLogger(__name__)


def _prepare(conn, lane, context, message, *, root, revision, evidence,
             detail, qc_receipt, qc_key, max_qc_age, now):
    validate_lane(conn, lane)
    validate_archive_root(lane, root)
    exact_object(message, FIELDS, "bound proposal message")
    role = message["sender"]
    routes = {"research":("submit","revise"), "qc":("verify","request_changes"),
              "penny":("select","reject","defer")}
    if (role not in routes or message["action"] not in routes[role]
            or (message["task_id"],message["run_id"],message["proposal_id"],
                message["authority_ref"]) !=
               (lane.task_id,str(context["run_id"]),lane.proposal_id,lane.authority_ref)
            or context["task_id"] != lane.task_id):
        raise ValueError("Foreign bound proposal message")
    _claim(conn,context,SimpleNamespace(db=lane.db,submission=lane),
           phase="ready" if role=="research" else "review",profile=profile(lane,role))
    if role != "qc" and any(x is not None for x in (qc_receipt,qc_key,max_qc_age)):
        raise ValueError("Unexpected QC authorization")
    if role == "research":
        if detail is not None:
            raise ValueError("Research cannot issue a CEO decision")
        archive_evidence(root,lane,"revision",message["revision_sha256"],revision)
        archive_evidence(root,lane,"research-evidence",message["evidence_sha256"],evidence)
    else:
        if revision is not None:
            raise ValueError("Only Research may submit revision bytes")
        load_evidence(root,lane,"revision",message["revision_sha256"])
        if role == "qc":
            if detail is not None:
                raise ValueError("QC cannot issue a CEO decision")
            verify_qc_receipt(lane,message,evidence,qc_receipt,key=qc_key,
                              now=now,max_age=max_qc_age)
            archive_evidence(root,lane,"qc-evidence",message["evidence_sha256"],evidence)
        elif evidence is not None or detail is None:
            raise ValueError("CEO must supply only decision detail")
    return role


def run_bound_company(context, lane, message, *, archive_root, revision=None,
                      evidence=None, detail=None, qc_receipt=None, qc_key=None,
                      max_qc_age=None, connect=None, clock=time):
    """Apply one authenticated result, recovering only a proven terminal event."""
    attempted = False
    try:
        if connect is None:
            from hermes_cli.kanban_db_connect import connect_closing
            connect = connect_closing
        with connect(Path(lane.db)) as conn:
            now = int(clock())
            role = _prepare(conn,lane,context,message,root=archive_root,
                revision=revision,evidence=evidence,detail=detail,qc_receipt=qc_receipt,
                qc_key=qc_key,max_qc_age=max_qc_age,now=now)
            attempted = True
            if role == "penny":
                return apply_native_decision(conn,lane,context,message,detail,
                                             archive_root=archive_root,now=now)
            return apply_native_handoff(conn,lane,context,message,archive_root=archive_root,
                qc_receipt=qc_receipt,qc_evidence=evidence if role=="qc" else None,
                qc_key=qc_key,max_qc_age=max_qc_age,now=now)
    except Exception:
        if attempted:
            try:
                # Only a previously authenticated worker may attempt recovery.
                # Re-open the native DB after the execution connection closes.
                reconcile = reconcile_native_decision if role=="penny" else reconcile_native_handoff
                with connect(Path(lane.db)) as conn:
                    recovered = reconcile(conn,lane,context["run_id"],
                                           archive_root=archive_root,now=int(clock()))
                from penny.qc.common import canonical_sha256
                if (recovered["status"] == "reconciled"
                        and recovered["native_mutation"] is False
                        and recovered["message_sha256"] == canonical_sha256(message)):
                    return recovered
            except Exception as exc:
                logger.warning("Bound company recovery refused (%s)",type(exc).__name__)
        logger.warning("Bound company result stopped; preserve native evidence")
        raise
