"""Synthetic authenticated upstream history shared by native decision tests."""
from hashlib import sha256
from types import SimpleNamespace as Row

from penny.qc.common import canonical_bytes, canonical_sha256
from penny.qc.private_record import persist_private_record
from penny.runtime.native_decision_history import metadata
from penny.runtime.native_proposal_history import SCHEMA, intent_key, summary
from penny.runtime.proposal_qc_receipt import issue_qc_receipt


def seed_upstream(case, common):
    # The complete lifecycle test separately executes real native adapters.
    # Here, provide exact synthetic persisted intents and terminal rows so
    # decision-specific failures can be isolated without a second scheduler.
    research = dict(common, message_id="research-1", run_id="1", sender="research",
                    recipient="qc", action="submit", evidence_sha256="c"*64)
    evidence = b"synthetic independently checked proposal"
    case.qc = dict(common, message_id="qc-1", run_id="2", sender="qc",
                   recipient="penny", action="verify",
                   evidence_sha256=sha256(evidence).hexdigest())
    receipt = issue_qc_receipt(case.lane, case.qc, evidence, key=b"q"*32, now=70)
    case.research = Row(id=1, profile="penny-research", started_at=10, ended_at=60,
        outcome="review_requested", status="review", metadata=metadata(research),
        summary=summary(research))
    case.qc_run = Row(id=2, profile="qc", started_at=70, ended_at=80,
        outcome="review_requested", status="review", metadata=metadata(case.qc),
        summary=summary(case.qc))
    case.events = [
        Row(id=1,run_id=1,kind="claimed",payload={"source_status":"ready"}),
        Row(id=2,run_id=1,kind="review_requested",
            payload={"implementer":"penny-research","reviewer":"qc"}),
        Row(id=3,run_id=2,kind="claimed",payload={"source_status":"review"}),
        Row(id=4,run_id=2,kind="review_requested",payload={"implementer":"qc","reviewer":"penny"}),
        Row(id=5,run_id=3,kind="claimed",payload={"source_status":"review"})]
    for rid, message, signed, claim, previous, stamp in (
            (1,research,None,1,None,10),(2,case.qc,receipt,3,2,70)):
        key = intent_key(case.lane, rid)
        token = canonical_sha256({"board":case.lane.board,"task":case.lane.task_id,
                                  "run":rid,"claim":claim,"previous":previous})
        intent = {"schema":SCHEMA,"key":key,"message":message,"qc_receipt":signed,
                  "verified_qc_sha256":None if signed is None else signed["message_sha256"],
                  "state_token":token,"prepared_at":stamp}
        persist_private_record(case.archive,key,canonical_bytes(intent),require_new=True)
