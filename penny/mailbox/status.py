"""Read-only local queue projection; never calls GitHub or the database."""
from .protocol import digest, uuid_text


def queue(ledger):
    for path in sorted(ledger.root.glob("inbox-*.json")):
        key = path.name[len("inbox-"):-len(".json")]
        if not uuid_text(key):
            raise ValueError("invalid inbox filename")
        inbox = ledger.read("inbox",key)
        if inbox is None or inbox["message"]["message_id"] != key:
            raise ValueError("invalid inbox receipt")
        entry = {"id":key,"inbox_sha256":digest(inbox),
                 "phase":"awaiting_approval"}
        admission = ledger.read("admitted",key)
        draft = ledger.read("draft",key)
        pending = ledger.read("pending",key)
        sent = ledger.read("sent",key)
        if admission is not None:
            if admission["inbox_sha256"] != entry["inbox_sha256"]:
                raise ValueError("admission receipt mismatch")
            entry.update(phase="admitted",task_id=admission["task_id"])
        if draft is not None:
            if admission is None or draft["task_id"] != admission["task_id"]:
                raise ValueError("draft receipt mismatch")
            entry.update(phase="awaiting_delivery_review",draft_sha256=digest(draft))
        if pending is not None:
            if draft is None or pending != draft:
                raise ValueError("pending receipt mismatch")
            entry["phase"]="delivery_uncertain"
        if sent is not None:
            if draft is None or sent["draft"] != draft:
                raise ValueError("sent receipt mismatch")
            entry.update(phase="sent",comment_id=sent["comment_id"])
        yield entry
