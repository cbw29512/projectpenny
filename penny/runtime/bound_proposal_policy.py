"""Read an explicitly provisioned proposal lane from the existing protected root."""
from dataclasses import dataclass
import logging
from pathlib import Path

from penny.qc.common import canonical_sha256, exact_object, integer
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import read_private_record
from penny.runtime.native_decision import validate_archive_root
from penny.runtime.native_decision_history import DecisionLane
from penny.runtime.proposal_source_review import SourceReview, parse_source_review
from penny.runtime.proposal_capture import CapturePlan, parse_plan
from penny.runtime.bound_learning import LearningScope, parse_learning_scope
from penny.runtime.research_route import ResearchReference, parse_reference

logger = logging.getLogger(__name__)
SCHEMA = "penny.native-proposal-policy/v1"
SOURCE_SCHEMA = "penny.native-proposal-policy/v2"
CAPTURE_SCHEMA = "penny.native-proposal-policy/v3"


@dataclass(frozen=True)
class ProposalPolicy:
    lane: DecisionLane
    archive_root: str
    max_context_bytes: int
    max_result_bytes: int
    source_review: SourceReview | None = None
    capture_plan: CapturePlan | None = None
    learning_scope: LearningScope | None = None
    research_route: ResearchReference | None = None


def load_proposal_policy(task_id, *, root=None):
    """A product policy is not a proposal policy; malformed data never falls back."""
    try:
        root=Path.home()/".penny-native" if root is None else Path(root)
        key=canonical_sha256({"board":"penny-business","task_id":task_id})
        row=strict_json(read_private_record(root,key,max_bytes=8*1024*1024))
        if not isinstance(row,dict):
            raise ValueError("Invalid protected business policy")
        if row.get("schema") not in (SCHEMA,SOURCE_SCHEMA,CAPTURE_SCHEMA):
            # The existing product loader validates its own exact schema.
            return None
        with_sources=row["schema"]==SOURCE_SCHEMA
        with_capture=row["schema"]==CAPTURE_SCHEMA
        exact_object(row,("schema","lane","archive_root","max_context_bytes",
                          "max_result_bytes")+(("source_review",) if with_sources else ())
                          +(("capture_plan",) if with_capture else ())
                          +(("learning_scope",) if "learning_scope" in row else ())
                          +(("research_route",) if "research_route" in row else ()),
                     "proposal policy")
        lane=DecisionLane(**row["lane"])
        if lane.board!="penny-business" or lane.task_id!=task_id or task_id=="t_15b3dc44":
            raise ValueError("Foreign protected proposal task")
        validate_archive_root(lane,row["archive_root"])
        archive=Path(row["archive_root"])
        if archive.is_relative_to(root) or root.is_relative_to(archive):
            raise ValueError("Proposal archive overlaps deployment policy")
        for name in ("max_context_bytes","max_result_bytes"):
            if not 1<=integer(row[name],name,2*1024*1024):
                raise ValueError("Missing proposal byte budget")
        remote = None
        if "research_route" in row:
            if not (with_sources or with_capture) or lane.qc_profile != "qc":
                raise ValueError("Remote Research requires local independent QC and reviewed sources")
            remote = parse_reference(row["research_route"], task_id=task_id,
                                     policy_root=root, workspace=lane.workspace,
                                     archive_root=archive)
        return ProposalPolicy(lane,row["archive_root"],row["max_context_bytes"],
                              row["max_result_bytes"],
                              parse_source_review(row["source_review"]) if with_sources else None,
                              parse_plan(row["capture_plan"]) if with_capture else None,
                              parse_learning_scope(row["learning_scope"],lane)
                              if "learning_scope" in row else None, remote)
    except Exception as exc:
        logger.warning("Protected proposal policy refused (%s)",type(exc).__name__)
        raise
