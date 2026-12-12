"""Retrieve exact prior proposal evidence for the current native assignee."""
from dataclasses import dataclass
import logging
from types import SimpleNamespace

from penny.qc.bound_runtime import _claim
from penny.qc.common import canonical_sha256, integer
from penny.runtime.native_decision import validate_archive_root
from penny.runtime.native_decision_history import kernel, unique, validate_lane
from penny.runtime.native_proposal import reconcile_native_handoff
from penny.runtime.native_proposal_history import profile, read_intent
from penny.runtime.proposal_evidence import load_evidence

logger = logging.getLogger(__name__)
TERMINAL = frozenset(("review_requested","changes_requested","completed","blocked"))


@dataclass(frozen=True)
class ProposalInputs:
    revision_sha256: str
    research_message_sha256: str
    revision: bytes
    research_evidence: bytes
    qc_message_sha256: str | None = None
    qc_evidence: bytes | None = None


def _prior(conn,lane,events,runs,before,root,now,expected):
    previous = [e for e in events if e.id < before.id and e.kind in TERMINAL]
    if not previous:
        raise ValueError("Missing preceding proposal handoff")
    event = previous[-1]
    run = unique([r for r in runs if r.id == event.run_id],"prior input run")
    claim = unique([e for e in events if e.run_id == run.id and e.kind == "claimed"],
                   "prior input claim")
    proof = reconcile_native_handoff(conn,lane,run.id,archive_root=root,now=now)
    message = read_intent(root,lane,run.id)["message"]
    if (proof["status"] != "reconciled" or proof["state"] != expected
            or proof["native_mutation"] is not False
            or proof["message_sha256"] != canonical_sha256(message)
            or proof["revision_sha256"] != message["revision_sha256"]):
        raise ValueError("Unproven preceding proposal input")
    return message,run,claim


def read_bound_inputs(conn,lane,context,*,archive_root,now):
    """Read inputs addressed to a live role; accept no caller-selected history."""
    try:
        validate_lane(conn,lane)
        validate_archive_root(lane,archive_root)
        integer(now,"input read time")
        if context["task_id"] != lane.task_id:
            raise ValueError("Foreign proposal task")
        roles = {profile(lane,role):role for role in ("research","qc","penny")}
        role = roles[context["profile"]]
        phase = "ready" if role == "research" else "review"
        policy = SimpleNamespace(db=lane.db,submission=lane)
        _claim(conn,context,policy,phase=phase,profile=profile(lane,role))
        kb = kernel()
        runs = kb.list_runs(conn,lane.task_id)
        events = sorted(kb.list_events(conn,lane.task_id),key=lambda e:e.id)
        current = unique([r for r in runs if r.id == context["run_id"]],"input run")
        claim = unique([e for e in events if e.run_id == current.id and e.kind == "claimed"],
                       "input claim")
        if (current.profile != profile(lane,role) or current.ended_at is not None
                or current.outcome is not None or current.started_at > now
                or claim.payload.get("source_status","ready") != phase):
            raise ValueError("Input run is not active in the expected phase")
        expected = {"research":"correction","qc":"review","penny":"decision"}[role]
        msg,prior,prior_claim = _prior(conn,lane,events,runs,claim,archive_root,now,expected)
        if prior.ended_at > current.started_at or msg["recipient"] != role:
            raise ValueError("Preceding handoff is not addressed to current role")
        revision = msg["revision_sha256"]
        qc_message = qc_evidence = None
        if role != "qc":
            qc_message = canonical_sha256(msg)
            qc_evidence = load_evidence(archive_root,lane,"qc-evidence",msg["evidence_sha256"])
            research,research_run,_ = _prior(conn,lane,events,runs,prior_claim,
                                            archive_root,now,"review")
            if (research_run.ended_at > prior.started_at
                    or research["revision_sha256"] != revision
                    or research["recipient"] != "qc"):
                raise ValueError("QC input revision differs from Research handoff")
        else:
            research = msg
        result = ProposalInputs(revision,canonical_sha256(research),
            load_evidence(archive_root,lane,"revision",revision),
            load_evidence(archive_root,lane,"research-evidence",research["evidence_sha256"]),
            qc_message,qc_evidence)
        # Never return bytes after the authenticated run loses its fence.
        _claim(conn,context,policy,phase=phase,profile=profile(lane,role))
        return result
    except Exception as exc:
        logger.warning("Bound proposal input refused (%s)",type(exc).__name__)
        raise
