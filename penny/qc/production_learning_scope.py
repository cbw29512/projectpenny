"""Explicit protected scope for reusing earlier production review lessons."""
from dataclasses import dataclass
import logging

from .common import exact_object, integer, text

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReviewPredecessor:
    task_id: str
    contract_id: str
    contract_version: str


@dataclass(frozen=True)
class ProductionLearningScope:
    predecessors: tuple
    max_context_bytes: int


def parse_production_scope(row, task_id):
    try:
        exact_object(row,("predecessors","max_context_bytes"),"production learning scope")
        cap=integer(row["max_context_bytes"],"learning context byte cap",20000)
        if not cap or type(row["predecessors"]) is not list or not 1<=len(row["predecessors"])<=4:
            raise ValueError("Missing bounded production predecessor scope")
        predecessors=[]
        for item in row["predecessors"]:
            exact_object(item,("task_id","contract_id","contract_version"),"production predecessor")
            for key in item:
                text(item[key],key,160)
            if item["task_id"] in (task_id,"t_15b3dc44"):
                raise ValueError("Unapproved production learning predecessor")
            predecessors.append(ReviewPredecessor(**item))
        if len({p.task_id for p in predecessors})!=len(predecessors):
            raise ValueError("Duplicate production learning predecessor")
        return ProductionLearningScope(tuple(predecessors),cap)
    except Exception as exc:
        logger.warning("Production learning scope refused (%s)",type(exc).__name__)
        raise
