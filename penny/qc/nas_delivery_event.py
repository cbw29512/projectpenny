"""Owner-only NAS delivery event; no task transition or new scheduler."""
import logging
from pathlib import Path
import re

from .common import canonical_bytes, canonical_sha256, digest, exact_object, integer
from .nas_delivery_receipt import SCHEMA, delivery_key, record
from .ollama_transport import strict_json
from .private_record import read_private_record

logger = logging.getLogger(__name__)
EVENT = "penny_nas_delivered"
MARKER = "penny_owner_alerts"
FIELDS = ("schema", "task_id", "review_run_id", "request_sha256",
          "receipt_sha256", "revision", "inventory_sha256")


def owner_subscription(sub, recipient):
    """Only the already approved passive default-owner email route."""
    return (bool(recipient) and sub.get("platform", "").lower() == "email"
            and sub.get("chat_id") == recipient and not sub.get("thread_id")
            and sub.get("notifier_profile") == "default"
            and sub.get("delivery_mode") == "notify"
            and (sub.get("delivery_metadata") or {}).get(MARKER) == "v1")


def publish(conn, ack, accepted, receipt_root, *, kb, subscriptions, recipient):
    """Caller holds the native write transaction and current acceptance proof.

    Persist receipt before appending a task-scoped notification event. If the
    process fails between the two writes, the next verified transfer repairs
    the event. SQLite serializes duplicate acknowledgements; no task state,
    retry budget or assignment is changed.
    """
    try:
        if not conn.in_transaction:
            raise ValueError("Native delivery transaction required")
        result = record(ack, accepted, receipt_root)
        task, run = ack["task_id"], ack["review_run_id"]
        matches = [s for s in subscriptions(conn, task) if owner_subscription(s, recipient)]
        if len(matches) != 1:
            raise ValueError("Verified NAS delivery recorded; approved owner alert route missing")
        rows = conn.execute(
            "SELECT payload FROM task_events WHERE task_id=? AND run_id=? AND kind=? LIMIT 2",
            (task, run, EVENT)).fetchall()
        if rows:
            if len(rows) != 1 or canonical_bytes(strict_json(rows[0][0])) != canonical_bytes(ack):
                raise ValueError("Conflicting native delivery event")
        else:
            # Use the pinned native event writer inside its transaction.
            kb._append_event(conn, task, EVENT, ack, run_id=run)
        return result
    except Exception:
        logger.exception("Verified delivery event publication stopped")
        raise


def delivery_message(task_id, run_id, payload, *, load_policy):
    """Render only exact, protected receipt identities, never model text."""
    try:
        exact_object(payload, FIELDS, "delivery event")
        if (payload["schema"] != SCHEMA or payload["task_id"] != task_id
                or not re.fullmatch(r"t_[a-f0-9]{8}", task_id)
                or integer(payload["review_run_id"], "review run") <= 0
                or type(run_id) is not int or run_id != payload["review_run_id"]):
            raise ValueError("Delivery event identity differs")
        for field in ("request_sha256", "receipt_sha256", "revision", "inventory_sha256"):
            digest(payload[field], field)
        policy = load_policy(task_id)
        raw = read_private_record(Path(policy.receipt_root), delivery_key(payload), max_bytes=4096)
        if raw != canonical_bytes(payload):
            raise ValueError("Delivery event differs from protected receipt")
        return ("Penny | Product accepted and NAS delivery verified\n"
                + "Task: " + task_id + "\n"
                + "NAS product folder: " + task_id + "-" + payload["request_sha256"] + "\n"
                + "Revision: " + payload["revision"] + "\n"
                + "QC receipt sha256: " + payload["receipt_sha256"] + "\n"
                + "Delivery receipt sha256: " + canonical_sha256(payload))
    except Exception as exc:
        logger.warning("Delivery notification refused (%s)", type(exc).__name__)
        return None
