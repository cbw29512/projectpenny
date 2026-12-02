"""Build exact immutable mailbox drafts without database or network access."""
import logging
from uuid import NAMESPACE_URL, uuid5

from .protocol import VERSION, validate

logger = logging.getLogger(__name__)
TERMINAL = frozenset({"succeeded", "failed", "expired", "canceled"})
WAITING = frozenset({"queued", "running"})


class DraftReviewRequired(ValueError):
    """A completed answer does not fit the wire contract; retain it privately."""


def build_draft(ledger, key, record, admission, row):
    """Never truncate answers, disclose diagnostics, or invent successful text."""
    try:
        state = row["state"]
        if state in WAITING:
            return {"status": state}
        if state not in TERMINAL or row["status"] != state:
            raise ValueError("terminal evidence mismatch")
        seconds = row["compute_seconds"]
        if type(seconds) is not int or seconds < 0:
            raise ValueError("invalid compute duration")
        body = (row["result"] if state == "succeeded" else
                "Local task " + state + ". No successful answer.")
        message = {
            "protocol": VERSION,
            "message_id": str(uuid5(NAMESPACE_URL, "penny-mailbox:" + admission["task_id"])),
            "kind": "result", "sender": "penny", "recipient": "mentor",
            "reply_to": key, "body": body,
        }
        try:
            validate(message)
        except ValueError:
            # Only a successful result that cannot satisfy the wire limit
            # needs content review. Its full text stays in the task outcome.
            if state == "succeeded":
                raise DraftReviewRequired("successful answer requires local review") from None
            raise
        draft = {"repo_id": record["repo_id"], "issue": record["issue"],
                 "task_id": admission["task_id"], "state": state,
                 "compute_seconds": seconds, "message": message}
        ledger.put("draft", key, draft)
        return draft
    except Exception as exc:
        logger.warning("Mailbox draft not created (%s)", type(exc).__name__)
        raise
