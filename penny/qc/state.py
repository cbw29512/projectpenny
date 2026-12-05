"""Pure fenced review state transitions; persistence belongs to the existing scheduler."""
from dataclasses import dataclass, replace
from .common import digest, integer, uuid_text

ACTIVE = {"leased", "fetching", "validating", "reviewing"}
TERMINAL = {"pass", "fail", "blocked"}
NEXT = {"leased": {"fetching"}, "fetching": {"validating"},
        "validating": {"reviewing"}, "reviewing": {"pass", "fail"}}


@dataclass(frozen=True)
class ReviewState:
    review_id: str
    revision: str
    phase: str
    lease_epoch: int
    lease_until: int | None
    attempts: int
    updated_at: int


def new_state(review_id, revision, *, now):
    uuid_text(review_id, "review ID")
    digest(revision, "revision", (40, 64))
    integer(now, "current time")
    return ReviewState(review_id, revision, "eligible", 0, None, 0, now)


def _check_state(state):
    if not isinstance(state, ReviewState):
        raise ValueError("Invalid QC review state")
    uuid_text(state.review_id, "review ID")
    digest(state.revision, "revision", (40, 64))
    if state.phase not in ACTIVE | TERMINAL | {"eligible"}:
        raise ValueError("Invalid QC review phase")
    integer(state.lease_epoch, "lease epoch")
    integer(state.attempts, "attempt count")
    integer(state.updated_at, "state timestamp")
    if state.lease_until is not None:
        integer(state.lease_until, "lease expiry")
    if state.phase in ACTIVE and (state.lease_until is None or state.lease_epoch == 0 or state.attempts == 0):
        raise ValueError("Active QC state requires a fenced lease")
    if state.phase in TERMINAL | {"eligible"} and state.lease_until is not None:
        raise ValueError("Eligible or terminal QC state cannot retain a lease")


def claim(state, *, now, lease_seconds, max_attempts):
    _check_state(state)
    integer(now, "current time")
    if state.phase != "eligible":
        raise ValueError("Only eligible reviews can be claimed")
    integer(lease_seconds, "lease duration")
    integer(max_attempts, "attempt limit")
    if lease_seconds == 0 or max_attempts == 0 or state.attempts >= max_attempts:
        raise ValueError("QC retry or lease budget exhausted")
    return replace(state, phase="leased", lease_epoch=state.lease_epoch + 1,
                   lease_until=now + lease_seconds, attempts=state.attempts + 1,
                   updated_at=now)


def advance(state, target, *, now, expected_epoch):
    _check_state(state)
    integer(now, "current time")
    integer(expected_epoch, "lease epoch")
    if type(target) is not str or target not in ACTIVE | TERMINAL:
        raise ValueError("Invalid QC target phase")
    if state.phase not in ACTIVE or expected_epoch != state.lease_epoch:
        raise ValueError("Stale or invalid QC lease")
    if state.lease_until is None or state.lease_until <= now:
        raise ValueError("QC lease expired")
    allowed = target == "blocked" or target in NEXT.get(state.phase, set())
    if not allowed:
        raise ValueError("Invalid QC state transition")
    terminal = target in TERMINAL
    return replace(state, phase=target, lease_until=None if terminal else state.lease_until,
                   updated_at=now)


def reclaim_expired(state, *, now):
    _check_state(state)
    integer(now, "current time")
    if state.phase not in ACTIVE or state.lease_until is None or state.lease_until > now:
        return state
    # Incrementing the epoch fences every result from the expired worker.
    return replace(state, phase="eligible", lease_epoch=state.lease_epoch + 1,
                   lease_until=None, updated_at=now)
