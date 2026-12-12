"""Narrow the existing held calculator card to its actual product directory.

Use Hermes' pinned native workspace setter, never relocate or rewrite artifacts.
The gateway must already be stopped by the owner. No task release.
"""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys

logger = logging.getLogger(__name__)
TASK = "t_195fa06f"
RELATIVE = Path("products/profit-calculator")
PIN = "a6d60eda2aa6d0bf59189a79647ca8e35600a141"


def reconcile(conn, home, *, kb, setter, capture, expected_digest, apply=False):
    """Only narrow the known held assignment; reject any foreign state."""
    try:
        broad = home / "Penny"
        target = broad / RELATIVE
        if (not target.is_dir() or target.resolve(strict=True) != target
                or broad.resolve(strict=True) != broad):
            raise ValueError("Existing canonical calculator directory required")
        task = kb.get_task(conn, TASK)
        if (task is None or task.status != "blocked" or task.assignee != "penny"
                or task.workspace_kind != "dir" or task.current_run_id is not None
                or task.claim_lock is not None or task.workspace_path not in (str(broad), str(target))):
            raise ValueError("Unexpected held calculator assignment; no workspace change")
        raw = capture(target)
        if sha256(raw).hexdigest() != expected_digest:
            raise ValueError("Existing calculator digest changed; preserve and reconcile")
        before = task.workspace_path
        if apply and before != str(target):
            setter(conn, TASK, target)
            task = kb.get_task(conn, TASK)
            if (task.workspace_path != str(target) or task.status != "blocked"
                    or task.current_run_id is not None or task.assignee != "penny"):
                raise RuntimeError("Native workspace readback differs")
        if capture(target) != raw:
            raise RuntimeError("Calculator changed during workspace reconciliation")
        return {"task_id": TASK, "previous_workspace": before,
                "target_workspace": str(target), "artifact_sha256": expected_digest,
                "applied": apply, "task_released": False}
    except Exception as exc:
        logger.error("Calculator workspace reconciliation stopped: %s", exc)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner only")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        live = home / ".hermes/hermes-agent"
        sys.path.insert(0, str(live))
        from hermes_cli import kanban_db as kb
        from hermes_cli.kanban_db_workspace import set_workspace_path
        from hermes_cli.gateway import find_gateway_pids
        from hermes_cli.kanban_db_dispatch import _worker_alive
        from install_bound_held import check_boards, git
        from penny.qc.common import canonical_sha256, digest, ValidationLimits
        from penny.qc.private_record import read_private_record
        from penny.qc.workspace_capture import snapshot_workspace
        if git(live, "rev-parse", "HEAD").decode().strip() != PIN:
            raise ValueError("Installed Hermes revision differs")
        name = "hermes_cli/kanban_db_workspace.py"
        if (live / name).read_bytes() != git(live, "show", PIN + ":" + name):
            raise ValueError("Native workspace setter differs from pinned source")
        digest(args.expected_sha256, "calculator identity")
        key = canonical_sha256({"board":"penny-business","task_id":TASK})
        try:
            read_private_record(home / ".penny-native", key, max_bytes=8*1024*1024)
        except FileNotFoundError:
            pass
        else:
            raise ValueError("Existing calculator policy must be reconciled before workspace change")
        check_boards(home / ".hermes", _worker_alive)
        if args.apply and find_gateway_pids(all_profiles=True):
            raise ValueError("Stop the existing gateway before changing workspace")
        db = home / ".hermes/kanban/boards/penny-business/kanban.db"
        limits = ValidationLimits(262144,8,262144,262144,32,32,32,32,32,1000,240)
        def capture(path):
            return snapshot_workspace(str(path),frozenset({"index.html"}),limits=limits)["index.html"]
        mode = "rw" if args.apply else "ro"
        with closing(sqlite3.connect(db.as_uri()+"?mode="+mode,uri=True,timeout=5)) as conn:
            conn.row_factory = sqlite3.Row
            if args.apply and find_gateway_pids(all_profiles=True):
                raise ValueError("Gateway restarted during maintenance")
            report = reconcile(conn,home,kb=kb,setter=set_workspace_path,capture=capture,
                               expected_digest=args.expected_sha256,apply=args.apply)
        print(json.dumps(report,sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Owner workspace repair refused (%s)",type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
