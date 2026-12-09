"""Read existing native Research/QC handoff history and protected intents."""
import logging

from penny.qc.common import canonical_bytes, canonical_sha256, digest, exact_object, integer
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import read_private_record
from penny.runtime.native_decision_history import kernel, metadata, unique, validate_lane
from penny.runtime.proposal_handoff import FIELDS, ProposalSnapshot, plan_proposal
from penny.runtime.proposal_qc_receipt import BODY_FIELDS, SCHEMA as RECEIPT_SCHEMA

logger = logging.getLogger(__name__)
SCHEMA = "penny.native-proposal-intent/v2"
MAX_BYTES = 32768
ACTIONS = {"submit": ("research", "qc", "review"),
           "revise": ("research", "qc", "review"),
           "request_changes": ("qc", "research", "correction"),
           "verify": ("qc", "penny", "decision")}


def intent_key(lane, run_id):
    return canonical_sha256({"kind":"proposal-handoff-intent", "board":lane.board,
                             "task":lane.task_id, "run":run_id})


def profile(lane, role):
    return {"research":lane.research_profile, "qc":lane.qc_profile, "penny":"penny"}[role]


def summary(message):
    return "Proposal handoff sha256:" + canonical_sha256(message)


def read_intent(root, lane, run_id):
    key = intent_key(lane, run_id)
    raw = read_private_record(root, key, max_bytes=MAX_BYTES)
    row = exact_object(strict_json(raw), ("schema","key","message","verified_qc_sha256","qc_receipt",
                                         "state_token","prepared_at"), "proposal intent")
    if row["schema"] != SCHEMA or row["key"] != key or canonical_bytes(row) != raw:
        raise ValueError("Invalid proposal intent")
    msg = exact_object(row["message"], FIELDS, "proposal message")
    if (msg["task_id"], msg["run_id"], msg["proposal_id"], msg["authority_ref"]) != (
            lane.task_id, str(run_id), lane.proposal_id, lane.authority_ref):
        raise ValueError("Proposal intent identity mismatch")
    # Recovery reads only a service-owned immutable intent created after
    # authentication. Do not require a fresh receipt or re-send a transition.
    receipt = row["qc_receipt"]
    if msg["sender"] == "qc":
        exact_object(receipt, (*BODY_FIELDS, "tag"), "archived QC receipt")
        if (receipt["schema"] != RECEIPT_SCHEMA or receipt["board"] != lane.board
                or receipt["profile"] != lane.qc_profile
                or receipt["message_sha256"] != canonical_sha256(msg)
                or row["verified_qc_sha256"] != receipt["message_sha256"]
                or integer(receipt["issued_at"], "receipt time") > row["prepared_at"]):
            raise ValueError("Archived QC receipt differs")
        digest(receipt["tag"], "archived QC tag")
    elif receipt is not None or row["verified_qc_sha256"] is not None:
        raise ValueError("Unexpected archived QC receipt")
    return row


def prove_terminal(lane, run, claim, event, intent, *, now):
    """Prove the native mutation, never infer delivery from an intent alone."""
    msg = intent["message"]
    sender, recipient, state = ACTIONS[msg["action"]]
    if ((msg["sender"], msg["recipient"]) != (sender, recipient)
            or run.profile != profile(lane, sender)
            or claim.payload.get("source_status", "ready") != ("review" if sender == "qc" else "ready")
            or not claim.id < event.id
            or run.ended_at is None or type(intent["prepared_at"]) is not int
            or not run.started_at <= intent["prepared_at"] <= run.ended_at <= now
            or (sender == "qc" and intent["verified_qc_sha256"] != canonical_sha256(msg))
            or run.summary != summary(msg)):
        raise ValueError("Native proposal terminal provenance mismatch")
    if msg["action"] == "request_changes":
        if (run.outcome != "changes_requested" or event.kind != "changes_requested"
                or run.status not in ("ready", "todo")
                or event.payload.get("reason") != summary(msg)
                or event.payload.get("implementer") != profile(lane, recipient)
                or event.payload.get("reviewer") != profile(lane, sender)
                or event.payload.get("status") != run.status):
            raise ValueError("Native proposal correction proof mismatch")
    elif (run.outcome != "review_requested" or run.status != "review"
            or event.kind != "review_requested"
            or event.payload.get("implementer") != profile(lane, sender)
            or event.payload.get("reviewer") != profile(lane, recipient)
            or not isinstance(run.metadata, dict)
            or any(run.metadata.get(k) != v for k,v in metadata(msg).items())):
        raise ValueError("Native proposal handoff proof mismatch")
    return state


def plan_from_history(conn, lane, message, *, archive_root, verified_qc_sha256, now):
    """Select prior state from native history, never from sender-supplied status."""
    try:
        validate_lane(conn, lane)
        exact_object(message, FIELDS, "proposal message")
        sender, _, _ = ACTIONS[message["action"]]
        if (message["task_id"], message["proposal_id"], message["authority_ref"]) != (
                lane.task_id, lane.proposal_id, lane.authority_ref):
            raise ValueError("Foreign proposal identity")
        kb = kernel()
        runs = kb.list_runs(conn, lane.task_id)
        events = sorted(kb.list_events(conn, lane.task_id), key=lambda e:e.id)
        run = unique([r for r in runs if str(r.id) == message["run_id"]], "proposal run")
        claim = unique([e for e in events if e.run_id == run.id and e.kind == "claimed"], "proposal claim")
        if (run.profile != profile(lane, sender) or run.started_at > now
                or claim.payload.get("source_status", "ready") != ("review" if sender == "qc" else "ready")):
            raise ValueError("Wrong native proposal worker phase")
        previous = [e for e in events if e.id < claim.id and e.kind in
                    ("review_requested","changes_requested","completed","blocked")]
        used = sum(e.kind == "changes_requested" for e in previous)
        revision, state, previous_id = None, "new", None
        old_evidence = None
        fence = {}
        if previous:
            event = previous[-1]
            if event.kind=="blocked":
                raise ValueError("Prior proposal block requires explicit reconciliation")
            prior = unique([r for r in runs if r.id == event.run_id], "prior proposal run")
            prior_claim = unique([e for e in events if e.run_id == prior.id and e.kind == "claimed"],
                                 "prior proposal claim")
            intent = read_intent(archive_root, lane, prior.id)
            state = prove_terminal(lane, prior, prior_claim, event, intent, now=now)
            if prior.ended_at > run.started_at:
                raise ValueError("Overlapping proposal runs")
            revision = intent["message"]["revision_sha256"]
            previous_id = event.id
            # The planner charges the correction when Research revises, not
            # when QC requests it. Native history already contains that request.
            if state == "correction":
                used -= 1
                # Evidence-only corrections must prove the exact preceding
                # Research submission that the QC correction addressed.
                if message["action"] == "revise" and message["revision_sha256"] == revision:
                    older = [e for e in previous if e.id < prior_claim.id]
                    if not older:
                        raise ValueError("Missing preceding Research evidence")
                    entry = older[-1]
                    source = unique([r for r in runs if r.id == entry.run_id], "Research run")
                    source_claim = unique([e for e in events if e.run_id == source.id and e.kind == "claimed"], "Research claim")
                    research = read_intent(archive_root, lane, source.id)
                    if (prove_terminal(lane, source, source_claim, entry, research, now=now) != "review"
                            or source.ended_at > prior.started_at
                            or research["message"]["revision_sha256"] != revision):
                        raise ValueError("Unproven preceding Research evidence")
                    old_evidence = research["message"]["evidence_sha256"]
                    fence["research_message"] = canonical_sha256(research["message"])
        token = canonical_sha256({"board":lane.board,"task":lane.task_id,
            "run":run.id,"claim":claim.id,"previous":previous_id,**fence})
        snapshot = ProposalSnapshot(lane.proposal_id, state, token, revision,
            lane.task_id, str(run.id), lane.authority_ref, used, lane.correction_limit,
            verified_qc_message_sha256=verified_qc_sha256,
            prior_research_evidence_sha256=old_evidence)
        plan = plan_proposal(snapshot, message, authenticated_role=sender)
        return plan, run, claim, events
    except Exception as exc:
        logger.warning("Native proposal history refused (%s)", type(exc).__name__)
        raise
