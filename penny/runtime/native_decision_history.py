"""Native proposal-decision provenance. Read-only; no scheduler or new ledger."""
from dataclasses import dataclass
import logging
from pathlib import Path

from penny.qc.common import canonical_sha256, integer, text, exact_object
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


def prove_decision_input(conn, lane, message, *, archive_root, now):
    """Derive CEO authority from the existing protected native QC handoff.

    A caller cannot nominate a QC message or its digest. The last terminal
    proposal transition before this CEO claim must be a reconciled QC verify.
    Local imports avoid a cycle with the shared native proposal history.
    """
    try:
        from penny.runtime.native_proposal import reconcile_native_handoff
        from penny.runtime.native_proposal_history import read_intent

        validate_lane(conn, lane)
        integer(now, "current time")
        exact_object(message, FIELDS, "decision message")
        if (message["task_id"], message["proposal_id"], message["authority_ref"]) != (
                lane.task_id, lane.proposal_id, lane.authority_ref):
            raise ValueError("Proposal identity or authority differs")
        kb = kernel()
        runs = kb.list_runs(conn, lane.task_id)
        events = sorted(kb.list_events(conn, lane.task_id), key=lambda e: e.id)
        decision = unique([r for r in runs if str(r.id) == message["run_id"]], "CEO run")
        claim = unique([e for e in events if e.run_id == decision.id and e.kind == "claimed"], "CEO claim")
        if (decision.profile != "penny" or claim.payload.get("source_status") != "review"
                or decision.started_at > now):
            raise ValueError("Wrong native CEO phase")
        previous = [e for e in events if e.id < claim.id and e.kind in
                    ("review_requested", "changes_requested", "completed", "blocked")]
        if not previous or previous[-1].kind != "review_requested":
            raise ValueError("Missing preceding QC handoff")
        handoff = previous[-1]
        qc = unique([r for r in runs if r.id == handoff.run_id], "QC run")
        # The upstream reconciler checks the protected v2 receipt, exact
        # intent fence, previous Research revision and native terminal event.
        # It never repeats a mutation or refreshes an already accepted receipt.
        proof = reconcile_native_handoff(conn, lane, qc.id,
                                         archive_root=archive_root, now=now)
        intent = read_intent(archive_root, lane, qc.id)
        qc_message = intent["message"]
        if (proof["status"] != "reconciled" or proof["state"] != "decision"
                or proof["native_mutation"] is not False
                or qc.profile != lane.qc_profile or qc.ended_at is None
                or qc.ended_at > decision.started_at
                or qc_message["action"] != "verify"
                or proof["message_sha256"] != canonical_sha256(qc_message)
                or proof["revision_sha256"] != message["revision_sha256"]):
            raise ValueError("Native authenticated QC provenance mismatch")
        # Include the authenticated archived intent in the decision fence.
        # A changed receipt cannot silently replace the reviewed revision.
        used = sum(e.kind == "changes_requested" for e in previous)
        token = canonical_sha256({"board":lane.board, "task":lane.task_id,
            "run":decision.id, "claim_event":claim.id, "qc_event":handoff.id,
            "qc_intent":canonical_sha256(intent)})
        snapshot = ProposalSnapshot(lane.proposal_id, "decision", token,
            proof["revision_sha256"], lane.task_id, str(decision.id),
            lane.authority_ref, used, lane.correction_limit)
        plan = plan_proposal(snapshot, message, authenticated_role="penny")
        return plan, decision, claim, events
    except Exception as exc:
        logger.warning("Native decision history refused (%s)", type(exc).__name__)
        raise
