"""Classify native proposal history without treating staging as a failed run."""
import logging

logger = logging.getLogger(__name__)
TERMINAL = frozenset(("review_requested", "changes_requested", "completed", "blocked"))


def prior_terminal_events(events, before):
    """Exclude only an owner-created, explicitly released initial staging hold."""
    try:
        history = sorted((e for e in events if e.id < before), key=lambda e: e.id)
        ignored = None
        if len(history) >= 3:
            created, hold = history[:2]
            # A native creation hold has no worker run. It is not an outcome
            # and cannot confer authorization: the authenticated claim still
            # controls capture, inference and submission.
            if (created.kind == "created" and created.run_id is None
                    and created.payload.get("status") == "blocked"
                    and hold.kind == "blocked" and hold.run_id is None
                    and hold.payload == {"reason": "initial_status",
                                         "status": "blocked", "actor": "owner"}):
                for event in history[2:]:
                    if event.kind in TERMINAL or event.kind == "claimed":
                        break
                    if event.kind == "unblocked" and event.run_id is None:
                        ignored = hold.id
                        break
        return [e for e in history if e.kind in TERMINAL and e.id != ignored]
    except Exception as exc:
        logger.warning("Proposal staging history refused (%s)", type(exc).__name__)
        raise
