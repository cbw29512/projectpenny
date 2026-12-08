"""Native proposal-decision provenance. Read-only; no scheduler or new ledger."""
from dataclasses import dataclass
import logging
from pathlib import Path

from penny.qc.common import canonical_sha256, digest, integer, text, exact_object
from penny.runtime.proposal_handoff import FIELDS, ProposalSnapshot, plan_proposal

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DecisionLane:
    # Provisioned by the trusted runtime, not by model arguments.
    board: str
    db: str
    task_id: str
    workspace: str
    proposal_id: str
    authority_ref: str
    research_profile: str
    qc_profile: str
    correction_limit: int


def kernel():
    from hermes_cli import kanban_db
    return kanban_db


def validate_lane(conn, lane):
    try:
        if type(lane) is not DecisionLane:
            raise ValueError("Missing approved decision lane")
        for field in ("board", "task_id", "proposal_id", "authority_ref"):
            text(getattr(lane, field), field, 160)
        if (lane.task_id == "t_15b3dc44" or lane.research_profile != "penny-research"
                or lane.qc_profile not in ("qc", "nucbox-qc")):
            raise ValueError("Unapproved proposal lane")
        integer(lane.correction_limit, "approved correction limit")
        # Pin the actual native connection, not a supplied board name alone.
        for value in (lane.db, lane.workspace):
            path = Path(value)
            if not path.is_absolute() or path.resolve(strict=True) != path:
                raise ValueError("Noncanonical native proposal path")
        rows = conn.execute("PRAGMA database_list").fetchall()
        main = [Path(row[2]).resolve(strict=True) for row in rows if row[1] == "main"]
        if main != [Path(lane.db)]:
            raise ValueError("Foreign proposal board connection")
    except Exception as exc:
        logger.warning("Native decision lane refused (%s)", type(exc).__name__)
        raise


def unique(rows, label):
    if len(rows) != 1:
        raise ValueError("Missing unique " + label)
    return rows[0]


def metadata(message):
    # Shared exact native run metadata for both QC handoff and CEO decision.
    return {"penny_proposal_message_sha256": canonical_sha256(message),
            "penny_proposal_revision_sha256": message["revision_sha256"]}


def prove_decision_input(conn, lane, message, qc_message, *, verified_qc_sha256, now):
    """Derive the decision snapshot from actual prior QC handoff history.

    Independent QC evidence authentication is still the trusted caller's
    responsibility; a model cannot supply verified_qc_sha256 as authority.
    """
    try:
        validate_lane(conn, lane)
        integer(now, "current time")
        exact_object(message, FIELDS, "decision message")
        exact_object(qc_message, FIELDS, "verified QC message")
        digest(verified_qc_sha256, "independently checked QC message")
        if canonical_sha256(qc_message) != verified_qc_sha256:
            raise ValueError("Independent QC evidence differs")
        for msg in (message, qc_message):
            if (msg["task_id"], msg["proposal_id"], msg["authority_ref"]) != (
                    lane.task_id, lane.proposal_id, lane.authority_ref):
                raise ValueError("Proposal identity or authority differs")
        if ((qc_message["sender"], qc_message["recipient"], qc_message["action"]) !=
                ("qc", "penny", "verify") or qc_message["previous_revision_sha256"] is not None
                or qc_message["revision_sha256"] != message["revision_sha256"]):
            raise ValueError("QC did not verify this revision")
        for key in ("message_id", "run_id"):
            text(qc_message[key], key, 160)
        digest(qc_message["evidence_sha256"], "QC evidence digest")
        digest(qc_message["revision_sha256"], "verified revision")
        kb = kernel()
        runs = kb.list_runs(conn, lane.task_id)
        events = sorted(kb.list_events(conn, lane.task_id), key=lambda e: e.id)
        decision = unique([r for r in runs if str(r.id) == message["run_id"]], "CEO run")
        qc = unique([r for r in runs if str(r.id) == qc_message["run_id"]], "QC run")
        claim = unique([e for e in events if e.run_id == decision.id and e.kind == "claimed"], "CEO claim")
        handoffs = [e for e in events if e.kind == "review_requested" and e.id < claim.id]
        handoff = unique([e for e in handoffs if e.run_id == qc.id], "QC handoff")
        qc_claim = unique([e for e in events if e.run_id == qc.id and e.kind == "claimed"], "QC claim")
        if (decision.profile != "penny" or claim.payload.get("source_status") != "review"
                or qc.profile != lane.qc_profile or qc.outcome != "review_requested"
                or qc.status != "review" or qc.ended_at is None
                or not qc.started_at <= qc.ended_at <= decision.started_at <= now
                or qc_claim.payload.get("source_status") != "review"
                or not qc_claim.id < handoff.id < claim.id or handoffs[-1].id != handoff.id
                or handoff.payload.get("implementer") != lane.qc_profile
                or handoff.payload.get("reviewer") != "penny"
                or not isinstance(qc.metadata, dict)
                or any(qc.metadata.get(k) != v for k, v in metadata(qc_message).items())):
            raise ValueError("Native QC-to-CEO provenance mismatch")
        prior = [e for e in handoffs if e.id < qc_claim.id]
        if (not prior or prior[-1].payload.get("implementer") != lane.research_profile
                or prior[-1].payload.get("reviewer") != lane.qc_profile):
            raise ValueError("Research-to-QC provenance missing")
        researcher = unique([r for r in runs if r.id == prior[-1].run_id], "Research run")
        if (researcher.profile != lane.research_profile or researcher.outcome != "review_requested"
                or researcher.ended_at is None or researcher.ended_at > qc.started_at
                or not isinstance(researcher.metadata, dict)
                or researcher.metadata.get("penny_proposal_revision_sha256") != message["revision_sha256"]):
            raise ValueError("Research revision not bound to QC handoff")
        used = sum(e.kind == "changes_requested" and e.id < qc_claim.id for e in events)
        token = canonical_sha256({"board":lane.board, "task":lane.task_id,
            "run":decision.id, "claim_event":claim.id, "qc_event":handoff.id,
            "qc_message":verified_qc_sha256})
        snapshot = ProposalSnapshot(lane.proposal_id, "decision", token,
            qc_message["revision_sha256"], lane.task_id, str(decision.id),
            lane.authority_ref, used, lane.correction_limit)
        plan = plan_proposal(snapshot, message, authenticated_role="penny")
        return plan, decision, claim, events
    except Exception as exc:
        logger.warning("Native decision history refused (%s)", type(exc).__name__)
        raise
