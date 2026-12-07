#!/usr/bin/env bash
# Verify the actual upstream compact read on a disposable board; no inference.
# With an explicitly stopped gateway, the operator can then apply the staged
# two-file runtime patch. Do not interrupt an active production assignment.
set -Eeuo pipefail
umask 077
trap 'echo "Compact-read preparation failed at line $LINENO; inspect private evidence." >&2' ERR
PIN=a6d60eda2aa6d0bf59189a79647ca8e35600a141
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
PATCH="$ROOT/patches/hermes-a6d60eda-compact-own-card-show.patch"
if [[ $# != 2 ]]; then
    echo "Usage: $0 /absolute/hermes-source /absolute/hermes-runtime-python" >&2
    exit 2
fi
SOURCE="$1"
PY="$2"
[[ "$SOURCE" = /* && "$PY" = /* && -x "$PY" ]]
[[ "$(git -C "$SOURCE" rev-parse HEAD)" = "$PIN" ]]
# Do not overwrite a local change to either runtime target.
git -C "$SOURCE" diff --quiet "$PIN" -- tools/kanban_tools.py tools/kanban_tools_schemas.py
git -C "$SOURCE" apply --check --include=tools/kanban_tools.py --include=tools/kanban_tools_schemas.py "$PATCH"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/penny-compact-stage.XXXXXXXX")"
mkdir -m 700 "$WORK/source" "$WORK/home" "$WORK/hermes" "$WORK/tmp"
echo "Private evidence: $WORK"
git -C "$SOURCE" archive "$PIN" | tar -x -C "$WORK/source"
cd "$WORK/source"
git apply --check "$PATCH"
git apply "$PATCH"
env -i PATH="$PATH" HOME="$WORK/home" HERMES_HOME="$WORK/hermes" \
    HERMES_KANBAN_HOME="$WORK/hermes" TMPDIR="$WORK/tmp" \
    PYTHONPATH="$WORK/source" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
    "$PY" - "$WORK/source" <<'PYTHON' | tee "$WORK/probe.log"
import json
import logging
import os
from pathlib import Path
import sys

logging.basicConfig(level=logging.INFO)
try:
    # Real upstream database and tool handlers, isolated from production.
    from hermes_cli import kanban_db as kb
    from hermes_cli import kanban_db_connect as kbc
    from tools import kanban_tools as kt
    source = Path(sys.argv[1]).resolve()
    for module in (kb, kbc, kt):
        if not Path(module.__file__).resolve().is_relative_to(source):
            raise RuntimeError("Unexpected import outside staged source")
    kb.init_db()
    conn = kbc.connect()
    try:
        tid = kb.create_task(conn, title="Compact response probe", assignee="probe",
                             body="Preserve every required output.")
        kb.claim_task(conn, tid)
        rid = kb._current_run_id(conn, tid)
        for n in range(12):
            kb.add_comment(conn, tid, "probe", f"Historical evidence {n}: " + "x" * 700)
        kb.add_comment(conn, tid, "operator", "Newest checkpoint: do not restart extraction.")
    finally:
        conn.close()
    os.environ["HERMES_PROFILE"] = "probe"
    os.environ["HERMES_KANBAN_TASK"] = tid
    os.environ["HERMES_KANBAN_RUN_ID"] = str(rid)
    compact_raw = kt._handle_show({})
    full_raw = kt._handle_show({"include_history": True})
    compact, full = json.loads(compact_raw), json.loads(full_raw)
    assert compact["history_omitted"] is True
    for key in ("task", "parents", "children", "comments", "unsatisfied_parents"):
        assert compact[key] == full[key], key
    assert compact["task"]["id"] == tid
    assert compact["task"]["status"] == "running"
    assert compact["comments"][-1]["body"] == "Newest checkpoint: do not restart extraction."
    for key in ("runs", "events", "worker_context"):
        assert key not in compact and key in full, key
    assert len(compact_raw.encode()) < len(full_raw.encode())
    del os.environ["HERMES_KANBAN_TASK"]
    del os.environ["HERMES_KANBAN_RUN_ID"]
    outside = json.loads(kt._handle_show({"task_id": tid}))
    assert "worker_context" in outside and "runs" in outside
    print(json.dumps({"status": "passed", "compact_bytes": len(compact_raw.encode()),
                      "full_bytes": len(full_raw.encode()),
                      "saved_bytes": len(full_raw.encode()) - len(compact_raw.encode())}))
except Exception:
    logging.exception("Native compact-read probe failed")
    raise SystemExit(1)
PYTHON
# Preserve exact original files for a later operator-controlled maintenance window.
mkdir -m 700 "$WORK/original"
for file in kanban_tools.py kanban_tools_schemas.py; do
    cp -p "$SOURCE/tools/$file" "$WORK/original/$file"
done
echo "STAGED: $WORK"
echo "Native read-only smoke passed; no model, live board, gateway or source changed."
echo "Do not install until all affected gateway workers are idle and gateway is stopped."
