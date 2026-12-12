#!/usr/bin/env python3
"""Owner-only native queue staging. Default is read-only; --apply holds cards."""
import argparse
from contextlib import closing
import json
import logging
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

from supervised_pilot_specs import COMMON, PILOTS

logger = logging.getLogger(__name__)
REVISION = "a6d60eda2aa6d0bf59189a79647ca8e35600a141"
BOARD = "penny-business"
ORIGINALS = {"t_15b3dc44": r"genesis|scripture",
             "t_195fa06f": r"profit calculator",
             "t_36b0a252": r"first sellable"}


def plan(conn, products):
    """Preserve originals and refuse ambiguous existing project assignments."""
    rows = list(conn.execute("SELECT id,title,status,assignee,workspace_path,"
                             "workspace_kind,idempotency_key FROM tasks LIMIT 201"))
    if len(rows) > 200:
        raise ValueError("Board exceeds pilot planning bound")
    indexed = {row["id"]: row for row in rows}
    for key, pattern in ORIGINALS.items():
        if key not in indexed or not re.search(pattern, indexed[key]["title"], re.I):
            raise ValueError("Original card identity mismatch: " + key)
        if indexed[key]["status"] == "archived":
            raise ValueError("Original card archived: " + key)
    results = [{"key":"calculator", "id":"t_195fa06f", "action":"reuse",
                "status":indexed["t_195fa06f"]["status"]}]
    for pilot in PILOTS:
        key = "supervised-pilot-v1:" + pilot.key
        matches = [r for r in rows if r["idempotency_key"] == key]
        workspace = products/pilot.folder
        if workspace.resolve() != workspace or not workspace.is_relative_to(products):
            raise ValueError("Unsafe pilot workspace")
        if len(matches) > 1:
            raise ValueError("Duplicate pilot key: " + pilot.key)
        if matches:
            row = matches[0]
            if (row["title"] != pilot.title or row["status"] == "archived"
                    or row["workspace_path"] != str(workspace)
                    or row["workspace_kind"] != "dir"):
                raise ValueError("Pilot identity conflict: " + pilot.key)
            results.append({"key":pilot.key, "id":row["id"], "action":"reuse",
                            "status":row["status"]})
            continue
        conflicts = [r for r in rows if r["status"] != "archived"
                     and not (pilot.key == "bible" and r["id"] == "t_15b3dc44")
                     and re.search(pilot.pattern, r["title"], re.I)]
        if conflicts:
            results.append({"key":pilot.key, "action":"reconcile",
                            "matches":[{"id":r["id"],"title":r["title"],
                                        "status":r["status"]} for r in conflicts]})
        else:
            results.append({"key":pilot.key,"action":"create","status":"blocked"})
    return results


def stage(conn, products, kb):
    """Native atomic transaction; never change an existing task or dispatch."""
    with kb.write_txn(conn):
        results = plan(conn, products)
        if any(r["action"] == "reconcile" for r in results):
            return results
        definitions = {pilot.key:pilot for pilot in PILOTS}
        for row in results:
            if row["action"] != "create":
                continue
            pilot = definitions[row["key"]]
            tid = kb.create_task(conn, title=pilot.title, body=pilot.objective+COMMON,
                assignee="penny", created_by="owner", workspace_kind="dir",
                workspace_path=str(products/pilot.folder), parents=pilot.parents,
                board=BOARD, project_id="", initial_status="blocked",
                completion_contract="local-only",
                idempotency_key="supervised-pilot-v1:"+pilot.key)
            task = kb.get_task(conn, tid)
            if (task is None or task.status != "blocked" or task.assignee != "penny"
                    or task.workspace_path != str(products/pilot.folder)):
                raise ValueError("Native held card verification failed")
            row.update(id=tid,action="created")
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        home = Path.home()
        root = home/".hermes/hermes-agent"
        db = home/".hermes/kanban/boards"/BOARD/"kanban.db"
        products = home/"Penny/products"
        if (sys.platform != "darwin" or not products.is_dir()
                or any(p.resolve(strict=True) != p for p in (root, db, products))
                or not db.is_file()):
            raise ValueError("Unexpected target or missing canonical board")
        revision = subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],
                                           text=True,timeout=5).strip()
        if revision != REVISION:
            raise ValueError("Native source revision mismatch")
        sys.path.insert(1,str(root))
        from hermes_cli import kanban_db as kb
        if Path(kb.__file__).resolve() != root/"hermes_cli/kanban_db.py":
            raise ValueError("Unexpected native kernel import")
        mode = "rw" if args.apply else "ro"
        with closing(sqlite3.connect(db.as_uri()+"?mode="+mode,uri=True,
                                    isolation_level=None,timeout=10)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            if not args.apply:
                conn.execute("PRAGMA query_only=ON")
            rows = stage(conn, products, kb) if args.apply else plan(conn, products)
        conflict = any(row["action"]=="reconcile" for row in rows)
        print(json.dumps({"mode":mode,"pilot_cards":rows,"needs_reconciliation":conflict,
                          "workers_released":False},indent=2))
        return 2 if conflict else 0
    except Exception:
        logger.exception("Supervised pilot staging refused")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
