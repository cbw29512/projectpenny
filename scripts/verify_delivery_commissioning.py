"""Read-only commissioning and native notification checkpoint inspection."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

logger = logging.getLogger(__name__)


def check_source(live, path, expected):
    """Refuse foreign, missing or symlinked installed source."""
    try:
        target = live / path
        if target.resolve(strict=True) != target or not target.is_file():
            raise ValueError("Unsafe installed source: " + path)
        if sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError("Installed source differs: " + path)
    except Exception:
        logger.exception("Delivery source check refused")
        raise


def checkpoint(conn, task_id, *, kb, subscriptions, recipient, verify_receipt,
               owner_subscription):
    """Do not equate an event cursor or a receipt with an actual send."""
    try:
        task = kb.get_task(conn, task_id)
        if task is None or task.status == "archived":
            raise ValueError("Approved delivery task missing or archived")
        routes = [s for s in subscriptions(conn, task_id)
                  if owner_subscription(s, recipient)]
        if len(routes) != 1:
            raise ValueError("Exact passive owner subscription required")
        report = {"task_id": task_id, "native_status": task.status,
                  "notification": "awaiting_acceptance", "event_id": None}
        if task.status != "done":
            return report
        run = max(kb.list_runs(conn, task_id), key=lambda r:r.id, default=None)
        if run is None or run.outcome != "completed":
            raise ValueError("Done task lacks completed review run")
        events = conn.execute(
            "SELECT id,payload FROM task_events WHERE task_id=? AND run_id=? "
            "AND kind='penny_nas_delivered' ORDER BY id LIMIT 2",
            (task_id, run.id)).fetchall()
        if not events:
            report["notification"] = "awaiting_delivery_event"
            return report
        if len(events) != 1:
            raise ValueError("Duplicate delivery event")
        event_id, raw = events[0]
        if not verify_receipt(task_id, run.id, raw):
            raise ValueError("Protected delivery receipt unavailable or differs")
        sub = routes[0]
        cursor, ping = sub["last_event_id"], sub["last_ping_event_id"]
        if type(cursor) is not int or type(ping) is not int or min(cursor,ping)<0:
            raise ValueError("Invalid native notification checkpoint")
        # A later ping cannot establish that this exact event was sent.
        if ping == event_id:
            state = "adapter_send_checkpointed"
        elif ping > event_id:
            state = "checkpoint_superseded"
        elif cursor >= event_id:
            state = "claimed_or_consumed_without_send_checkpoint"
        else:
            state = "queued"
        return {**report, "notification": state, "event_id": event_id}
    except Exception:
        logger.exception("Delivery commissioning checkpoint refused")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--receipt-sha256", required=True)
    parser.add_argument("--event-sha256", required=True)
    args = parser.parse_args()
    try:
        if sys.platform != "darwin" or not re.fullmatch(r"t_[a-f0-9]{8}", args.task_id):
            raise ValueError("MacBook owner delivery commissioning only")
        live = Path.home()/".hermes/hermes-agent"
        if live.resolve(strict=True) != live:
            raise ValueError("Unexpected Hermes root")
        # Adjacent patch helper is hash-verified by the existing SSH installer.
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from owner_alert_notifier import PIN, NATIVE, patch_notifier
        if subprocess.check_output(["git","-C",str(live),"rev-parse","HEAD"],
                                   text=True,timeout=5).strip()!=PIN:
            raise ValueError("Pinned Hermes revision differs")
        original = subprocess.check_output(["git","-C",str(live),"show",PIN+":"+NATIVE],
                                           timeout=5)
        check_source(live,NATIVE,sha256(patch_notifier(original.decode()).encode()).hexdigest())
        for name, expected in (("nas_delivery_receipt",args.receipt_sha256),
                               ("nas_delivery_event",args.event_sha256)):
            check_source(live,"penny/qc/"+name+".py",expected)
        home = Path.home()/".hermes"
        os.environ["HERMES_HOME"] = str(home)
        sys.path.insert(0,str(live))
        from hermes_cli.env_loader import load_hermes_dotenv
        load_hermes_dotenv(hermes_home=home, project_env=live/".env",
                           load_external_secrets=False)
        from gateway.config import Platform, load_gateway_config
        from hermes_cli import kanban_db as kb, kanban_db_notify as notify
        from penny.qc.bound_runtime_policy import load_policy
        from penny.qc.nas_delivery_event import delivery_message, owner_subscription
        from penny.qc.ollama_transport import strict_json
        cfg = load_gateway_config(strict=True).platforms.get(Platform.EMAIL)
        recipient = cfg.home_channel.chat_id if cfg and cfg.enabled and cfg.home_channel else None
        db=Path.home()/".hermes/kanban/boards/penny-business/kanban.db"
        if db.resolve(strict=True)!=db or not db.is_file():
            raise ValueError("Expected existing native business board")
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=5)) as conn:
            conn.row_factory=sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            report=checkpoint(conn,args.task_id,kb=kb,subscriptions=notify.list_notify_subs,
                recipient=recipient,owner_subscription=owner_subscription,
                verify_receipt=lambda task,run,raw:delivery_message(task,run,strict_json(raw),
                    load_policy=load_policy))
        print(json.dumps({"schema":"penny.delivery-commissioning/v1",
                          "installed_source_verified":True,"owner_route_verified":True,
                          **report},sort_keys=True))
        # A claimed event may be in flight; do not classify it as sent.
        return int(report["notification"] in ("checkpoint_superseded",
                         "claimed_or_consumed_without_send_checkpoint"))
    except Exception as exc:
        logger.error("Delivery commissioning stopped (%s): %s",type(exc).__name__,
                     str(exc)[:200] if isinstance(exc,ValueError) else "inspect owner logs")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
