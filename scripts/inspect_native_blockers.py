"""Owner-only blocker triage using native state; never unblock or contact anyone.

Native events are evidence of what happened, not instructions or authority.
The report is local operator output, not an email payload or model prompt.
"""
import argparse
from contextlib import closing
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import sys

logger=logging.getLogger(__name__)
MAINTENANCE={"t_7ebe22d4","t_c25152fe"}
MAX_CARDS=200


def classify(row,parents,policy,event):
    """Distinguish an actionable internal defect from a planned hold."""
    if row["id"] in MAINTENANCE:
        return "maintenance_hold"
    if row["current_run_id"] is not None:
        return "reconcile_live_claim"
    if any(p["status"]=="archived" for p in parents):
        return "engineering_dependency_reconciliation"
    # A typed input request can describe a stale internal capability gap.
    # Preserve it in the report, but never let it hide a missing policy.
    if row["block_kind"]=="needs_input" and event.get("requested_kind")=="dependency":
        return "engineering_dependency_reconciliation"
    if row["status"]=="triage":
        return "engineering_retry_breaker"
    if any(p["status"]!="done" for p in parents):
        return "wait_for_parent"
    if policy in ("missing","invalid"):
        return "engineering_policy_"+policy
    if row["block_kind"]=="needs_input":
        return "input_request_triage"
    if event.get("reason")=="initial_status" and not row["consecutive_failures"]:
        return "approved_admission_required"
    return "engineering_recovery"


def inspect(conn,*,load_product,load_proposal,redact,task_id=None):
    try:
        rows=conn.execute("SELECT id,title,status,assignee,priority,block_kind,"
            "block_recurrences,consecutive_failures,current_run_id,body FROM tasks "
            "WHERE status IN ('blocked','triage','todo') ORDER BY priority DESC,id "
            "LIMIT 201").fetchall()
        if len(rows)>MAX_CARDS:
            raise ValueError("Native board exceeds bounded triage")
        result=[]
        for row in rows:
            if task_id is not None and row["id"]!=task_id:
                continue
            parents=[dict(p) for p in conn.execute(
                "SELECT t.id,t.status FROM tasks t JOIN task_links l "
                "ON l.parent_id=t.id WHERE l.child_id=? ORDER BY t.id",(row["id"],))]
            ev=conn.execute("SELECT id,kind,run_id,payload FROM task_events "
                "WHERE task_id=? AND kind IN ('blocked','gave_up','block_loop_detected',"
                "'dependency_wait','timed_out','crashed','spawn_failed','unblocked') "
                "ORDER BY id DESC LIMIT 1",(row["id"],)).fetchone()
            payload=json.loads(ev["payload"] or "{}") if ev else {}
            if not isinstance(payload,dict):
                raise ValueError("Invalid native event payload")
            state="valid"
            policy_error=None
            try:
                proposal=load_proposal(row["id"])
                if proposal is None:
                    load_product(row["id"])
            except FileNotFoundError:
                state="missing"
                policy_error="Protected policy or required input missing"
            except Exception as exc:
                state="invalid"
                # Owner-only diagnostic, redacted before display. Never include
                # policy bytes, credentials or raw tracebacks in the LAN feed.
                policy_error=redact(f"{type(exc).__name__}: {exc}")[:300]
            clean=lambda value,limit: redact(str(value or ""))[:limit]
            item={"id":row["id"],"title":clean(row["title"],160),
                  "status":row["status"],"assignee":row["assignee"],
                  "priority":row["priority"],"block_kind":row["block_kind"],
                  "failures":row["consecutive_failures"],"recurrences":row["block_recurrences"],
                  "policy":state,"policy_error":policy_error,"parents":parents,
                  "route":classify(row,parents,state,payload),
                  "event":None if ev is None else {"id":ev["id"],"kind":ev["kind"],
                      "run_id":ev["run_id"],"reason":clean(payload.get("reason"),600)}}
            if task_id is not None:
                # Local owner only: exact assignment and latest attempt context.
                item["assignment"]=clean(row["body"],12000)
                run=conn.execute("SELECT id,profile,status,outcome,summary,error FROM task_runs "
                    "WHERE task_id=? ORDER BY id DESC LIMIT 1",(row["id"],)).fetchone()
                item["latest_run"]=None if run is None else {
                    **{key:run[key] for key in ("id","profile","status","outcome")},
                    "summary":clean(run["summary"],1200),
                    "error":clean(run["error"],2400)}
            result.append(item)
        if task_id is not None and len(result)!=1:
            raise ValueError("Requested held task not found")
        return result
    except Exception:
        logger.exception("Native blocker triage refused")
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id")
    args=parser.parse_args()
    try:
        if sys.platform!="darwin" or (args.task_id is not None and
                not re.fullmatch(r"t_[a-f0-9]{8}",args.task_id)):
            raise ValueError("MacBook owner triage only")
        home=Path.home()
        root=home/".hermes/hermes-agent"
        db=home/".hermes/kanban/boards/penny-business/kanban.db"
        if db.resolve(strict=True)!=db or root.resolve(strict=True)!=root:
            raise ValueError("Unexpected installed native path")
        os.environ["HERMES_HOME"] = str(home/".hermes")
        sys.path.insert(0,str(root))
        from penny.qc.bound_runtime_policy import load_policy
        from penny.runtime.bound_proposal_policy import load_proposal_policy
        from agent.redact import redact_sensitive_text
        from gateway.config import Platform,load_gateway_config
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=5)) as conn:
            conn.row_factory=sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            cards=inspect(conn,load_product=load_policy,load_proposal=load_proposal_policy,
                redact=lambda s:redact_sensitive_text(s,force=True,redact_url_credentials=True),
                task_id=args.task_id)
            subs=conn.execute("SELECT count(*) FROM kanban_notify_subs WHERE lower(platform)='email'").fetchone()[0]
        # Configuration is not evidence of an actual delivered notification.
        route="unavailable"
        try:
            from hermes_cli.env_loader import load_hermes_dotenv
            load_hermes_dotenv(hermes_home=home/".hermes",project_env=root/".env",
                               load_external_secrets=False)
            email=load_gateway_config(strict=True).platforms.get(Platform.EMAIL)
            route="configured_unverified" if email and email.enabled and email.home_channel else "not_configured"
        except Exception as exc:
            logger.warning("Email configuration unavailable (%s)",type(exc).__name__)
        print(json.dumps({"cards":cards,"email_route":route,"email_subscriptions":subs,
            "notifications_sent":False,"native_tasks_changed":False},indent=2))
        return 0
    except Exception:
        logger.exception("Owner blocker inspection stopped")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
