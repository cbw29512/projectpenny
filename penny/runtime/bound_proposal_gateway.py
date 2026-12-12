"""Use the existing native worker conversation and proposal handoff."""
import logging
from pathlib import Path
from time import time

from penny.runtime.bound_proposal_policy import load_proposal_policy
from penny.runtime.bound_proposal_worker import prepare_turn, apply_turn
from penny.runtime.bound_proposal_review import run_proposal_review
from penny.runtime.proposal_capture import resolve_capture
from penny.runtime.proposal_source_review import require_fresh_sources
from penny.runtime.research_route import execute_turn as execute_research_turn

logger = logging.getLogger(__name__)


def prepare_prompt(conn,context,policy,frame):
    """Use the same admission calculation before capture and actual inference."""
    try:
        turn=prepare_turn(conn,context,policy,now=int(time()))
        prompt="\n\n".join(p for p in (context["context"],frame["text"],turn.prompt) if p)
        if len(prompt.encode("utf-8"))>policy.max_context_bytes:
            raise ValueError("Complete proposal prompt exceeds approved byte budget")
        return turn,prompt
    except Exception as exc:
        logger.warning("Native proposal prompt refused (%s)",type(exc).__name__)
        raise


def run_proposal_turn(agent,frame,history,context,*,turn_author):
    """Return None for existing product policies; never downgrade a proposal."""
    try:
        policy=load_proposal_policy(context["task_id"])
        if policy is None:
            return None
        # Legacy proposal candidates cannot complete independent QC. Do not
        # spend model time producing a revision with no supported review lane.
        if policy.source_review is None and policy.capture_plan is None:
            raise ValueError("Independent source review route required before proposal dispatch")
        from hermes_cli.kanban_db_connect import connect_closing
        with connect_closing(Path(policy.lane.db)) as conn:
            policy=resolve_capture(conn,context,policy,
                preflight=lambda resolved: prepare_prompt(conn,context,resolved,frame))
        # Both pinned snapshots and newly captured sources must be usable
        # before any Research or CEO model conversation begins.
        require_fresh_sources(policy.source_review, now=int(time()))
        if context["profile"]==policy.lane.qc_profile:
            receipt=run_proposal_review(context,policy)
            return {"completed":True,"final_response":"Native proposal QC: "+receipt["state"]}
        from hermes_cli.turn_exit import turn_exit_code
        with connect_closing(Path(policy.lane.db)) as conn:
            # Recompute after capture and reauthenticate before inference.
            turn,prompt=prepare_prompt(conn,context,policy,frame)
        if turn.role=="research" and getattr(policy,"research_route",None) is not None:
            # A configured remote route is mandatory. Failure must never fall
            # back to the MacBook agent or bypass native output reconciliation.
            content=execute_research_turn(context,policy,turn,prompt)
        else:
            result=agent.run_conversation(prompt,conversation_history=history,
                                          turn_author=turn_author)
            if turn_exit_code(result,kanban_worker=True)!=0:
                return result
            content=result.get("final_response")
        receipt=apply_turn(context,policy,turn,content)
        return {"completed":True,"final_response":"Native proposal: "+receipt["state"]}
    except Exception as exc:
        logger.warning("Native proposal dispatch stopped (%s)",type(exc).__name__)
        raise
