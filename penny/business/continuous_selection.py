"""One explicitly approved operator selection across existing private lanes.

Not a service entrypoint: the restricted planner must never receive operator
credentials. Each existing admission adapter retains its own transaction,
authorization, route quotas, review gates and durable idempotency.
"""
import logging
from dataclasses import dataclass
from uuid import UUID

from penny.guardian.policy import identity_matches
from penny.memory.review import _valid_id
from .learning_planner import plan_next_lesson
from .discovery import plan_discovery

logger = logging.getLogger(__name__)

# Only known lane-local exhaustion allows another route. Global stops,
# ambiguous receipts and unexpected failures must not become fallback work.
LEARNING_EXHAUSTED = frozenset({
    "no_eligible_work", "hour_already_requested", "learning_quota",
})


@dataclass(frozen=True, slots=True)
class Selection:
    lane: str
    status: str
    task_id: UUID | None = None
    replayed: bool = False


def select_next(dsn, *, reviewer_id, confirmed=False):
    """Admit at most one new task per explicit call, using existing adapters.

    A replay is not a new assignment. Discovery is a private hypothesis
    draft, not verified research. Existing review gates remain in force.
    """
    try:
        if (confirmed is not True or not _valid_id(reviewer_id)
                or not identity_matches()):
            return Selection("none", "denied")
        learning = plan_next_lesson(
            dsn, reviewer_id=reviewer_id, confirmed=True)
        if learning.status not in LEARNING_EXHAUSTED:
            return Selection("learning", learning.status,
                             learning.task_id, learning.replayed)
        # Never proceed on an inconsistent or potentially admitted receipt.
        if learning.task_id is not None or learning.replayed:
            raise RuntimeError("inconsistent exhausted learning receipt")
        discovery = plan_discovery(
            dsn, reviewer_id=reviewer_id, confirmed=True)
        return Selection("discovery", discovery.status,
                         discovery.task_id, discovery.replayed)
    except Exception as exc:
        logger.error("Private work selection failed (%s)", type(exc).__name__)
        raise
