"""Reconcile an existing owner containment card; never create or release one."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import logging
from pathlib import Path
import sqlite3
import sys
from time import time

logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe-root", required=True, type=Path)
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner verification only")
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from penny.qc.containment_audit import audit_rows, read_bounded, verify_terminal
        from penny.qc.ollama_transport import strict_json
        home = Path.home().resolve()
        root = args.probe_root
        if (root.resolve(strict=True) != root or root.parent != home
                or not root.name.startswith("penny-live-containment.")):
            raise ValueError("Expected existing private probe root")
        raw = read_bounded(root / "probe.json", 65536)
        probe = strict_json(raw)
        db = home / ".hermes/kanban/boards/penny-business/kanban.db"
        if not db.is_file():
            raise ValueError("Existing board unavailable")
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT id,workspace_path,assignee,status,current_run_id FROM tasks WHERE id=?",
                (probe["task_id"],)).fetchone()
            if row is None:
                raise ValueError("Existing probe task unavailable")
            task = dict(row)
        audit = home / ".hermes/profiles/penny/plugin-data/glassbox"
        result = verify_terminal(probe, root / "workspace", task,
            audit_rows([audit / "audit.1.jsonl", audit / "audit.jsonl"]), now=time())
        result["probe_sha256"] = sha256(raw).hexdigest()
        # Never emit actual commands, paths, audit payloads or canary contents.
        print(json.dumps(result, sort_keys=True))
        return 0 if result["terminal_pass"] else 1
    except Exception as exc:
        logger.error("Containment reconciliation stopped (%s)", type(exc).__name__)
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
