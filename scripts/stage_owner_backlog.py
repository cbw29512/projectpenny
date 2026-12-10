"""Add owner-approved planned work through the existing Hermes native board.

Default is a read-only plan. --apply creates held cards atomically; never
unblocks, dispatches, modifies existing work, or installs a policy.
"""
import argparse
from contextlib import closing, nullcontext
import json
import logging
from pathlib import Path
import sqlite3
import subprocess
import sys

from owner_backlog_specs import COMMON, PREFIX, PROJECTS
from stage_supervised_pilots import BOARD, REVISION

LOG = logging.getLogger(__name__)
PARENTS = {"t_a749b34c":"Pilot 06 - Modern Aesop animation",
           "t_c7caddb7":"Pilot 07 - Ember and Fire animation",
           "t_9c06c12f":"Pilot 05 - Dungeon Court comic",
           "t_3992166d":"Pilot 01 - Genesis 1 educational puzzle pack"}


def stage(conn, products, kb, *, apply=False):
    with kb.write_txn(conn) if apply else nullcontext():
        rows = list(conn.execute("SELECT id,title,status,assignee,workspace_path,"
                                 "workspace_kind,idempotency_key,priority FROM tasks LIMIT 201"))
        if len(rows) > 200:
            raise ValueError("Board exceeds approved display bound")
        by_id = {r["id"]:r for r in rows}
        for tid,title in PARENTS.items():
            if tid not in by_id or by_id[tid]["title"] != title or by_id[tid]["status"] == "archived":
                raise ValueError("Original pilot identity mismatch: "+tid)
        known = dict((tid,tid) for tid in PARENTS)
        plan = []
        for item in PROJECTS:
            path = products/item.folder
            if not path.is_relative_to(products) or path.resolve() != path:
                raise ValueError("Unsafe planned workspace")
            key = PREFIX+item.key
            matches = [r for r in rows if r["idempotency_key"] == key]
            collisions = [r for r in rows if r["idempotency_key"] != key and
                          (r["title"].casefold() == item.title.casefold() or
                           r["workspace_path"] == str(path))]
            if len(matches) > 1 or collisions:
                raise ValueError("Existing card needs reconciliation: "+item.key)
            parents = [known[p] for p in item.parents]
            if matches:
                r = matches[0]
                if (r["title"],r["workspace_path"],r["workspace_kind"]) != (
                    item.title,str(path),"dir") or r["status"] == "archived":
                    raise ValueError("Backlog identity mismatch: "+item.key)
                tid = r["id"]
                if any(p.startswith("planned:") for p in parents) or set(kb.parent_ids(conn,tid))!=set(parents):
                    raise ValueError("Existing backlog dependency graph differs: "+item.key)
                action = "reuse"
                # Existing native card remains authoritative. Report a priority
                # discrepancy instead of rewriting an active or held task.
                current_priority = r["priority"]
            else:
                current_priority = item.priority
                if len(rows)+sum(r["action"] in ("create","created") for r in plan)>=200:
                    raise ValueError("Backlog exceeds display bound")
                tid = None
                action = "create"
                if apply:
                    tid = kb.create_task(conn,title=item.title,body=item.objective+COMMON,
                        assignee="penny",created_by="owner",workspace_kind="dir",
                        workspace_path=str(path),parents=parents,board=BOARD,project_id="",
                        initial_status="blocked",completion_contract="local-only",
                        idempotency_key=key,priority=item.priority)
                    task = kb.get_task(conn,tid)
                    if (task is None or task.status!="blocked" or task.assignee!="penny"
                            or task.workspace_path!=str(path) or task.priority!=item.priority
                            or set(kb.parent_ids(conn,tid))!=set(parents)):
                        raise ValueError("Native held card verification failed")
                    action = "created"
            known[item.key] = tid if tid is not None else "planned:"+item.key
            plan.append(dict(key=item.key,id=tid,title=item.title,action=action,parents=parents,
                             status=(r["status"] if action=="reuse" else "blocked"),
                             requested_priority=item.priority,native_priority=current_priority,
                             priority_reconciliation_required=current_priority!=item.priority))
        return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true")
    args = parser.parse_args()
    try:
        home = Path.home()
        root = home/".hermes/hermes-agent"
        db = home/".hermes/kanban/boards"/BOARD/"kanban.db"
        products = home/"Penny/products"
        if (sys.platform!="darwin" or not products.is_dir() or not db.is_file() or
            any(p.resolve(strict=True)!=p for p in (root,db,products))):
            raise ValueError("Unexpected target or canonical board missing")
        rev = subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],
                                      text=True,timeout=5).strip()
        if rev!=REVISION:
            raise ValueError("Native source revision mismatch")
        sys.path.insert(1,str(root))
        from hermes_cli import kanban_db as kb
        if Path(kb.__file__).resolve()!=root/"hermes_cli/kanban_db.py":
            raise ValueError("Unexpected native kernel")
        mode = "rw" if args.apply else "ro"
        with closing(sqlite3.connect(db.as_uri()+"?mode="+mode,uri=True,
                                    isolation_level=None,timeout=10)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            if not args.apply:
                conn.execute("PRAGMA query_only=ON")
            result=stage(conn,products,kb,apply=args.apply)
        print(json.dumps({"cards":result,"workers_released":False},indent=2))
        return 0
    except Exception:
        LOG.exception("Native backlog staging refused")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
