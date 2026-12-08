"""Reuse reconciled inspection history without changing criteria or evidence.

A prior rejection followed by acceptance proves historical review outcomes,
not that a reviewer was infallible or that a technique is newly qualified.
Only exact matching approved checks/criteria can affect execution order.
"""
from dataclasses import dataclass
import logging
from time import time

from .common import canonical_sha256
from .production_learning import prior_production_lessons
from . import hermes_review

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InspectionPriority:
    check_ids: frozenset = frozenset()
    criterion_ids: frozenset = frozenset()


def derive_priority(policy, lessons):
    """Match identical contract and criterion text, never historical prose."""
    try:
        lane=policy.submission
        review=policy.review_policy
        criteria=dict(lane.criteria)
        checks,semantic=set(),set()
        for lesson in lessons:
            if (lesson["contract_id"],lesson["contract_version"])!=(
                    lane.contract_id,lane.contract_version):
                continue
            checks.update(set(lesson["failed_checks"]) & review.required_check_ids)
            for finding in lesson["findings"]:
                cid=finding["criterion_id"]
                if (cid in review.semantic_map and cid in criteria
                        and lesson["criteria_sha256"].get(cid)==canonical_sha256(criteria[cid])):
                    semantic.add(cid)
        return InspectionPriority(frozenset(checks),frozenset(semantic))
    except Exception as exc:
        logger.warning("Inspection learning projection refused (%s)",type(exc).__name__)
        raise


def load_inspection_priority(conn,context,policy,*,clock=time):
    """Called only inside the authenticated native reviewer boundary."""
    try:
        if getattr(policy,"production_learning_scope",None) is None:
            return InspectionPriority()
        kb=hermes_review._kernel()
        runs=[r for r in kb.list_runs(conn,context["task_id"]) if r.id==context["run_id"]]
        if (len(runs)!=1 or runs[0].profile!=policy.review.reviewer_profile
                or runs[0].ended_at is not None or not 0<=runs[0].started_at<=int(clock())):
            raise ValueError("Active reviewer start is unproven")
        # Existing history reader verifies both exact native review receipts.
        # No source artifact or historical model prose enters the new prompt.
        lessons=prior_production_lessons(conn,policy,before=runs[0].started_at)
        result=derive_priority(policy,lessons)
        logger.info("Reconciled inspection history: %d lessons, %d prioritized checks, %d criteria",
                    len(lessons),len(result.check_ids),len(result.criterion_ids))
        return result
    except Exception as exc:
        logger.warning("Bound inspection learning stopped (%s)",type(exc).__name__)
        raise


def ordered_ids(approved, prioritized):
    """A permutation of all approved IDs: no omission, duplicate or added check."""
    try:
        ids=tuple(approved)
        if (len(set(ids))!=len(ids) or type(prioritized) is not frozenset
                or not prioritized.issubset(ids)):
            raise ValueError("Inspection priority exceeds approved coverage")
        return sorted(ids,key=lambda key:(key not in prioritized,key))
    except Exception as exc:
        logger.warning("Inspection order refused (%s)",type(exc).__name__)
        raise
