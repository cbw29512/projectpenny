#!/usr/bin/env python3
"""Owner-invoked read-only product review projection; no publication or recovery."""
import argparse
from contextlib import closing
import json
import logging
from pathlib import Path
import sqlite3
import subprocess
import sys
from time import monotonic, time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from penny.qc.bound_runtime_policy import load_policy
from penny.qc.review_history_metrics import MAX_TASKS, project_review_history
from penny.qc.review_metrics_transport import validate_review_metrics

logger = logging.getLogger(__name__)
HERMES_REVISION = "a6d60eda2aa6d0bf59189a79647ca8e35600a141"


def read_metrics(task_ids, *, now, loader=load_policy):
    """Explicit owner-approved task IDs only; hold a consistent SQLite read."""
    try:
        if not 1 <= len(task_ids) <= MAX_TASKS or len(set(task_ids)) != len(task_ids):
            raise ValueError("Invalid explicit task scope")
        policies = {task_id: loader(task_id) for task_id in task_ids}
        paths = {Path(policy.db) for policy in policies.values()}
        if len(paths) != 1:
            raise ValueError("Mixed native database scope")
        path = paths.pop()
        if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_file():
            raise ValueError("Unexpected native DB location")
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=1)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("PRAGMA trusted_schema=OFF")
            deadline = monotonic()+5
            conn.set_progress_handler(lambda: int(monotonic()>deadline), 1000)
            # Bound input before native helpers allocate their row lists.
            conn.execute("BEGIN")
            for task_id in policies:
                for table, cap in (("task_events", 2000), ("task_runs", 200)):
                    count = conn.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE task_id=?", (task_id,)).fetchone()[0]
                    if count > cap:
                        raise ValueError("Review history exceeds bounded scope")
            row = project_review_history(conn, policies, now=now)
            conn.rollback()
        # Preserve the read's timestamp. The receiving boundary checks actual age.
        return validate_review_metrics(row, now)
    except Exception as exc:
        logger.warning("Native review projection unavailable (%s)", type(exc).__name__)
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hermes-root", type=Path, required=True)
    parser.add_argument("--task-id", action="append", required=True)
    args = parser.parse_args()
    try:
        root = args.hermes_root.resolve(strict=True)
        revision = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"],
                                           text=True, timeout=5).strip()
        if revision != HERMES_REVISION:
            raise ValueError("Native source revision differs from qualified base")
        # Owner supplies the existing qualified native environment. This check
        # pins the source base; it is not a new runtime qualification.
        sys.path.insert(1, str(root))
        from hermes_cli import kanban_db
        if Path(kanban_db.__file__).resolve() != root/"hermes_cli/kanban_db.py":
            raise ValueError("Unexpected native kernel import")
        row = read_metrics(args.task_id, now=int(time()))
        print(json.dumps(row, allow_nan=False))
        return 0 if row is not None else 1
    except Exception as exc:
        logger.error("Review metrics read stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
