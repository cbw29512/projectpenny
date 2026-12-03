"""Read-only GitHub/receipt projection for the private local office."""
import argparse
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import tempfile

from .github import GitHub
from .ledger import Ledger
from .protocol import assignment, parse
from .status import queue

logger = logging.getLogger(__name__)
MAX_ROWS = 12


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("message time lacks timezone")
    return int(stamp.timestamp())


def project(client, ledger):
    issue = client.verify()
    candidates = [(issue, "issue")] + [(c, "comment") for c in client.comments()]
    return project_scan(client, ledger, candidates)


def project_scan(client, ledger, candidates):
    """Project only an already verified complete scan under the ledger lock."""
    phases = {row["id"]:row["phase"] for row in queue(ledger)}
    rows = []
    for item, kind in candidates:
        if item.get("user",{}).get("id") != client.config["actor_id"]:
            continue
        try:
            message = parse(item.get("body"))
        except (ValueError, TypeError, KeyError, RecursionError):
            continue
        if assignment(message):
            key = message["message_id"]
            record = ledger.read("inbox", key)
            if record != {"repo_id":client.config["repo_id"],"issue":client.config["issue"],
                          "source_kind":kind,"source_id":item["id"],"message":message}:
                continue
            # Incoming text is untrusted, explicitly labelled as such until approved.
            phase = phases[key]
            label = "Mentor assignment"
            text = message["body"]
        elif (kind == "comment" and message["kind"] == "result"
                and message["sender"] == "penny" and message["recipient"] == "mentor"
                and message["reply_to"] is not None):
            key = message["reply_to"]
            sent = ledger.read("sent",key)
            if (sent is None or sent["comment_id"] != item["id"]
                    or sent["draft"]["message"] != message):
                continue
            phase = "sent"
            label = "Penny reviewed reply"
            text = message["body"]
        else:
            continue
        rows.append({"at":timestamp(item["created_at"]),"id":message["message_id"],
                     "label":label,"phase":phase,"text":text})
    rows.sort(key=lambda row:(row["at"],row["id"]),reverse=True)
    return {"schema":"penny-kiosk-mailbox/v1",
            "sampled_at":int(datetime.now(timezone.utc).timestamp()),
            "rows":rows[:MAX_ROWS]}


def publish(path, state):
    # Atomic replacement. The containing directory is provisioned by the Maker;
    # its reader is the dedicated kiosk account, not the model worker.
    fd, name = tempfile.mkstemp(dir=path.parent,prefix=".display-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump(state,stream,ensure_ascii=True)
            stream.flush()
            os.fchmod(stream.fileno(),0o640)
            os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path.home()/".config/penny-mailbox")
    parser.add_argument("--transport-root",type=Path,
                        help="Separate private GitHub configuration; legacy root by default")
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    try:
        ledger = Ledger(args.root)
        with ledger.locked():
            state = project(GitHub(args.transport_root or ledger.root),ledger)
            publish(args.output,state)
        logger.info("Mailbox display refreshed: %s messages",len(state["rows"]))
        return 0
    except Exception as exc:
        logger.error("Mailbox display unavailable (%s)",type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
