"""Read prior native decisions from explicitly authorized predecessor lanes."""
from dataclasses import dataclass, asdict
import logging

from penny.qc.common import exact_object, text, integer
from penny.runtime.native_decision import reconcile_native_decision, validate_archive_root
from penny.runtime.native_decision_history import DecisionLane, validate_lane, kernel, unique
from penny.runtime.decision_archive import decision_context

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LearningScope:
    predecessors: tuple
    topics: frozenset
    limit: int


def parse_learning_scope(row, lane):
    try:
        exact_object(row,("predecessors","topics","limit"),"learning scope")
        limit=integer(row["limit"],"lesson limit",8)
        if not limit or type(row["predecessors"]) is not list or not 1<=len(row["predecessors"])<=8:
            raise ValueError("Missing bounded predecessor scope")
        if type(row["topics"]) is not list or not 1<=len(row["topics"])<=8:
            raise ValueError("Missing topic scope")
        topics=frozenset(text(t,"learning topic",160) for t in row["topics"])
        if len(topics)!=len(row["topics"]):
            raise ValueError("Duplicate learning topic")
        predecessors=tuple(DecisionLane(**p) for p in row["predecessors"])
        if len({p.task_id for p in predecessors})!=len(predecessors):
            raise ValueError("Duplicate predecessor")
        for p in predecessors:
            if (p.board,p.db,p.authority_ref)!=(lane.board,lane.db,lane.authority_ref) or p.task_id==lane.task_id:
                raise ValueError("Foreign predecessor lane")
        return LearningScope(predecessors,topics,limit)
    except Exception as exc:
        logger.warning("Learning scope refused (%s)",type(exc).__name__)
        raise


def prior_lessons(conn,policy,role,*,now):
    """Reconcile actual terminal CEO runs; never accept model-selected receipt IDs."""
    try:
        scope=getattr(policy,"learning_scope",None)
        if scope is None or role=="qc":
            return []
        if role not in ("research","penny"):
            raise ValueError("Unknown learning audience")
        receipts=[]
        for lane in scope.predecessors:
            validate_lane(conn,lane)
            validate_archive_root(lane,policy.archive_root)
            kb=kernel()
            event=unique([e for e in kb.list_events(conn,lane.task_id)
                          if e.kind=="completed"],"predecessor completion")
            run=unique([r for r in kb.list_runs(conn,lane.task_id)
                        if r.id==event.run_id],"predecessor run")
            if run.profile!="penny" or run.ended_at is None:
                raise ValueError("Predecessor is not a completed CEO decision")
            result=reconcile_native_decision(conn,lane,run.id,
                archive_root=policy.archive_root,now=now)
            if result["status"]!="reconciled":
                raise ValueError("Predecessor decision not reconciled")
            receipts.append(result["receipt"])
        return [asdict(r) for r in decision_context(policy.archive_root,receipts,
            authenticated_role=role,allowed_topics=scope.topics,now=now,
            max_records=8,limit=scope.limit)]
    except Exception as exc:
        logger.warning("Prior decision learning refused (%s)",type(exc).__name__)
        raise
