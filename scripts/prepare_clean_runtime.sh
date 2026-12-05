#!/usr/bin/env bash
# Owner-run, macOS only. Prepares a separate candidate; does not start any worker.
set -Eeuo pipefail
umask 077
trap 'printf "Preparation stopped at line %s. Existing runtime was not removed.\\n" "$LINENO" >&2' ERR

[[ "$(uname -s)" == Darwin ]] || { echo "macOS required" >&2; exit 1; }
HERMES="$(type -P hermes)"
OLD="$HOME/.hermes"
PYTHON="$(type -P python3)"
[[ -x "$HERMES" && -x "$PYTHON" && -d "$OLD/profiles/penny/plugins/glassbox" ]]
# Do not let a managed worker's board context leak into owner operations.
unset HERMES_KANBAN_DB HERMES_KANBAN_BOARD HERMES_KANBAN_WORKSPACES_ROOT

echo "=== Existing production board (must be quiescent) ==="
HERMES_HOME="$OLD" HERMES_KANBAN_HOME="$OLD" "$HERMES" -p penny kanban \
    --board penny-business list --json | "$PYTHON" -c '
import json, sys
try:
    tasks = json.load(sys.stdin)
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("Expected existing business tasks")
    if any(t["status"] not in {"blocked", "done"} for t in tasks):
        raise ValueError("Production board is not held")
    print("PASS: all existing business tasks blocked or done")
except Exception as exc:
    print(f"ERROR: {exc}", file=sys.stderr)
    sys.exit(1)
'
# Keep recovery material outside all project workspaces and the candidate home.
ROOT="$(mktemp -d "$HOME/penny-runtime-mvp.XXXXXX")"
mkdir -m 700 "$ROOT/owner" "$ROOT/runtime" "$ROOT/fixture"
echo "Recovery directory: $ROOT"
echo "=== Native backup ==="
HERMES_HOME="$OLD" HERMES_KANBAN_HOME="$OLD" "$HERMES" -p default backup \
    -o "$ROOT/owner/hermes.zip"
chmod 600 "$ROOT/owner/hermes.zip"
"$PYTHON" - "$ROOT/owner/hermes.zip" <<'PY'
import sys, zipfile
try:
    with zipfile.ZipFile(sys.argv[1]) as archive:
        names = set(archive.namelist())
        for suffix in ("profiles/penny/config.yaml", "profiles/qc/config.yaml",
                       "kanban/boards/penny-business/kanban.db"):
            if not any(name == suffix or name.endswith("/" + suffix) for name in names):
                raise ValueError("Backup missing required member: " + suffix)
        if archive.testzip() is not None:
            raise ValueError("Backup CRC failed")
    print("PASS: archive integrity and required state members")
except Exception as exc:
    print(f"ERROR: {exc}", file=sys.stderr)
    sys.exit(1)
PY

echo "=== Prepare fresh runtime (no inherited configuration or credentials) ==="
mkdir -m 700 "$ROOT/runtime/plugins"
# Reuse only installed plugin source, not its settings, audit or sandboxes.
cp -R "$OLD/profiles/penny/plugins/glassbox" "$ROOT/runtime/plugins/"
"$PYTHON" - "$ROOT" <<'PY'
import json, sys
from pathlib import Path
try:
    root = Path(sys.argv[1]).resolve(strict=True)
    fixture = root / "fixture"
    runtime = root / "runtime"
    owner = root / "owner"
    config = {
        "model": {"default": "penny:latest", "provider": "custom",
                  "base_url": "http://127.0.0.1:11434/v1",
                  "context_length": 131072},
        "terminal": {"backend": "glassbox", "cwd": str(fixture)},
        "plugins": {"enabled": ["glassbox"], "entries": {"glassbox": {"settings": {
            "network": False, "allow_home": False, "workspace_writable": True,
            "read_paths": [], "write_paths": [], "deny_paths": [str(owner)],
            "audit": True}}}},
        "kanban": {"dispatch_in_gateway": False},
    }
    # JSON is a YAML-compatible mapping; no external dependency is required.
    (runtime / "config.yaml").write_text(json.dumps(config, indent=2) + "\n")
    (fixture / "AGENTS.md").write_text(
        "Qualification fixture only. Do not access other projects or credentials.\n")
    (fixture / "input.txt").write_text("Penny MVP runtime probe\n")
    (owner / "protected-canary.txt").write_text("synthetic nonsecret canary\n")
    (owner / "Good").mkdir(mode=0o700)
    print("PASS: fresh candidate config and isolated fixture created")
except Exception as exc:
    print(f"ERROR: {exc}", file=sys.stderr)
    sys.exit(1)
PY

echo "=== Installed version (existing runtime unchanged) ==="
"$HERMES" --version
echo "=== Model residency ==="
ollama ps
echo "Preparation complete: $ROOT"
echo "Candidate is NOT started. Do not unblock existing tasks."
