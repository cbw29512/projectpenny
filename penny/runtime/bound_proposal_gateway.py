"""Use the existing native worker conversation and proposal handoff."""
import logging
from pathlib import Path
from time import time

from penny.runtime.bound_proposal_policy import load_proposal_policy
from penny.runtime.bound_proposal_worker import prepare_turn, apply_turn
from penny.runtime.bound_proposal_review import run_proposal_review
from penny.runtime.proposal_capture import resolve_capture

logger = logging.getLogger(__name__)


def run_proposal_turn(agent,frame,history,context,*,turn_author):
    """Return None for existing product policies; never downgrade a proposal."""
    try:
        policy=load_proposal_policy(context["task_id"])
        if policy is None:
            return None
        from hermes_cli.kanban_db_connect import connect_closing
        with connect_closing(Path(policy.lane.db)) as conn:
            policy=resolve_capture(conn,context,policy)
        if context["profile"]==policy.lane.qc_profile:
            receipt=run_proposal_review(context,policy)
            return {"completed":True,"final_response":"Native proposal QC: "+receipt["state"]}
        from hermes_cli.turn_exit import turn_exit_code
        with connect_closing(Path(policy.lane.db)) as conn:
            turn=prepare_turn(conn,context,policy,now=int(time()))
        # Native context supplies the assignment; archived data remains untrusted.
        prompt="\n\n".join(p for p in (context["context"],frame["text"],turn.prompt) if p)
        if len(prompt.encode("utf-8"))>policy.max_context_bytes:
            raise ValueError("Complete proposal prompt exceeds approved byte budget")
        result=agent.run_conversation(prompt,conversation_history=history,
                                      turn_author=turn_author)
        if turn_exit_code(result,kanban_worker=True)!=0:
            return result
        receipt=apply_turn(context,policy,turn,result.get("final_response"))
        return {"completed":True,"final_response":"Native proposal: "+receipt["state"]}
    except Exception as exc:
        logger.warning("Native proposal dispatch stopped (%s)",type(exc).__name__)
        raise
