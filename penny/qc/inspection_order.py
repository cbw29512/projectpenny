"""Dependency-free inspection ordering shared by the worker and history reader."""
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InspectionPriority:
    check_ids: frozenset = frozenset()
    criterion_ids: frozenset = frozenset()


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
