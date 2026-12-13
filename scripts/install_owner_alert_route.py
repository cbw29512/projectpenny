"""Commission passive owner alerts on the existing default Hermes email route.

Default is a read-only plan. Apply only during an owner-controlled stopped
gateway window. Native subscriptions start at the current event cursor.
"""
import argparse
from contextlib import closing
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

from owner_alert_notifier import MARKER,VERSION,NATIVE,PIN,patch_notifier
from owner_alert_notifier_v1 import patch_notifier as patch_previous_notifier
from owner_alert_notifier_v2 import patch_notifier as patch_terminal_notifier
from active_screen_install import write

logger=logging.getLogger(__name__)
MAINTENANCE=frozenset(("t_7ebe22d4","t_c25152fe"))


def subscription_plan(conn,kb,recipient,include_done=None):
    try:
        rows=conn.execute("SELECT id FROM tasks WHERE status NOT IN ('done','archived') "
                          "OR (status='done' AND id=?) ORDER BY id LIMIT 201",
                          (include_done,)).fetchall()
        if include_done is not None and not any(row["id"]==include_done for row in rows):
            raise ValueError("Explicit alert task missing or archived")
        if len(rows)>200:
            raise ValueError("Board exceeds approved subscription bound")
        plan=[]
        for row in rows:
            tid=row["id"]
            if tid in MAINTENANCE:
                continue
            matches=[s for s in kb.list_notify_subs(conn,tid)
                     if s["platform"].lower()=="email" and s["chat_id"]==recipient]
            if len(matches)>1:
                raise ValueError("Ambiguous existing email subscription")
            if matches:
                sub=matches[0]
                if (sub["delivery_mode"]!="notify" or sub.get("thread_id")
                    or sub.get("notifier_profile")!="default"
                    or sub.get("delivery_metadata",{}).get(MARKER)!=VERSION):
                    raise ValueError("Existing owner route has different authority; no replacement")
            plan.append((tid,not matches))
        return plan
    except Exception:
        logger.exception("Owner alert subscription plan refused")
        raise


def configure(conn,kb,recipient,plan,include_done=None):
    try:
        if subscription_plan(conn,kb,recipient,include_done)!=plan:
            raise ValueError("Subscription state changed before apply")
        for tid,needed in plan:
            if needed:
                kb.add_notify_sub(conn,task_id=tid,platform="email",chat_id=recipient,
                    chat_type="dm",notifier_profile="default",delivery_mode="notify",
                    delivery_metadata={MARKER:VERSION})
        verified=subscription_plan(conn,kb,recipient,include_done)
        if any(needed for _,needed in verified) or [x[0] for x in verified]!=[x[0] for x in plan]:
            raise RuntimeError("Native alert subscription readback differs")
        return len(verified)
    except Exception:
        logger.exception("Owner alert subscription apply stopped")
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipient",required=True)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--include-done-task",help="Explicit task awaiting verified delivery alert")
    parser.add_argument("--backup",type=Path)
    args=parser.parse_args()
    try:
        if sys.platform!="darwin" or not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+",args.recipient):
            raise ValueError("MacBook owner and explicit email address required")
        if args.include_done_task and not re.fullmatch(r"t_[a-f0-9]{8}",args.include_done_task):
            raise ValueError("Invalid explicit alert task")
        home=Path.home()
        root=home/".hermes/hermes-agent"
        db=home/".hermes/kanban/boards/penny-business/kanban.db"
        target=root/NATIVE
        if any(p.resolve(strict=True)!=p for p in (root,db,target)):
            raise ValueError("Unexpected native location")
        if subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],
                                  text=True,timeout=5).strip()!=PIN:
            raise ValueError("Pinned Hermes revision differs")
        original=subprocess.check_output(["git","-C",str(root),"show",PIN+":"+NATIVE],timeout=5)
        patched=patch_notifier(original.decode()).encode()
        before=target.read_bytes()
        previous=patch_previous_notifier(original.decode()).encode()
        terminal=patch_terminal_notifier(original.decode()).encode()
        if before not in (original,previous,terminal,patched):
            raise ValueError("Unknown native notifier modification")
        os.environ["HERMES_HOME"] = str(home/".hermes")
        sys.path.insert(0,str(root))
        # Direct SSH Python does not run the gateway CLI dotenv bootstrap.
        from hermes_cli.env_loader import load_hermes_dotenv
        load_hermes_dotenv(hermes_home=home/".hermes", project_env=root/".env",
                           load_external_secrets=False)
        from gateway.config import Platform,load_gateway_config
        from hermes_cli import kanban_db_notify as kb
        from hermes_cli.gateway import find_gateway_pids
        from hermes_cli.kanban_db_dispatch import _worker_alive
        from install_bound_held import check_boards
        cfg=load_gateway_config(strict=True).platforms.get(Platform.EMAIL)
        if (not cfg or not cfg.enabled or not cfg.home_channel
                or cfg.home_channel.chat_id!=args.recipient):
            raise ValueError("Configure and verify the exact owner email home route first")
        mode="rw" if args.apply else "ro"
        with closing(sqlite3.connect(db.as_uri()+"?mode="+mode,uri=True,
                     isolation_level=None,timeout=5)) as conn:
            conn.row_factory=sqlite3.Row
            if not args.apply:
                conn.execute("PRAGMA query_only=ON")
            plan=subscription_plan(conn,kb,args.recipient,args.include_done_task)
            if args.apply:
                if args.backup is None or not args.backup.is_absolute():
                    raise ValueError("New absolute private backup directory required")
                if find_gateway_pids(all_profiles=True):
                    raise ValueError("Stop existing gateway before installing owner route")
                check_boards(home/".hermes",_worker_alive)
                args.backup.mkdir(mode=0o700)
                write(args.backup/"kanban_watchers_notifier.py",before,0o600)
                if target.read_bytes()!=before or find_gateway_pids(all_profiles=True):
                    raise ValueError("Native notifier or gateway changed")
                write(target,patched,target.stat().st_mode & 0o777)
                if target.read_bytes()!=patched:
                    raise RuntimeError("Native notifier readback differs")
                # Leave the restrictive filter installed on any partial
                # subscription error. Unpatched Hermes could send attachments.
                count=configure(conn,kb,args.recipient,plan,args.include_done_task)
            else:
                count=len(plan)
        print(json.dumps({"status":"installed" if args.apply else "plan_valid",
            "eligible_subscriptions":count,"delivery_verified":False,
            "native_task_status_changed":False,"gateway_restarted":False}))
        return 0
    except Exception as exc:
        logger.error("Owner alert route stopped (%s): %s",type(exc).__name__,
                     str(exc)[:200] if isinstance(exc,ValueError) else "inspect local evidence")
        return 1


if __name__=="__main__":
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
