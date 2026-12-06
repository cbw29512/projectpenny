#!/usr/bin/env bash
# Owner-run native regression against the exact Hermes source. No live writes.
set -Eeuo pipefail
umask 077
trap 'echo "Native qualification stopped at line $LINENO; live Hermes unchanged." >&2' ERR

REV=a6d60eda2aa6d0bf59189a79647ca8e35600a141
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
PATCH="$ROOT/patches/hermes-a6d60eda-glassbox-kanban-cwd.patch"
if [[ $# != 2 ]]; then
    echo "Usage: $0 /absolute/hermes-source /absolute/hermes-venv/bin/python" >&2
    exit 2
fi
SOURCE="$1"
PYTHON="$2"
[[ "$SOURCE" = /* && "$PYTHON" = /* && -d "$SOURCE" && -x "$PYTHON" ]]
[[ -f "$PATCH" ]]
git -C "$SOURCE" cat-file -e "$REV^{commit}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/penny-native-qualification.XXXXXXXX")"
mkdir -m 700 "$WORK/source" "$WORK/home" "$WORK/hermes" "$WORK/tmp"
echo "Private qualification evidence: $WORK"
echo "Pinned Hermes revision: $REV"
git -C "$SOURCE" archive "$REV" | tar -x -C "$WORK/source"
cd -- "$WORK/source"
git apply --check "$PATCH"
git apply "$PATCH"
TEST=tests/gateway/test_kanban_glassbox_workspace.py
# A clean environment excludes live profile variables, tokens and gateway sockets.
# Reuse existing dependencies without installing, updating, or writing to them.
run_python() {
    env -i PATH="$PATH" HOME="$WORK/home" HERMES_HOME="$WORK/hermes" \
        HERMES_KANBAN_HOME="$WORK/hermes" TMPDIR="$WORK/tmp" \
        PYTHONPATH="$WORK/source" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
        PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 "$PYTHON" "$@"
}
run_python -c '
import importlib.util, pathlib, sys
try:
    root = pathlib.Path.cwd().resolve()
    for name in ("gateway.session_kanban", "gateway.session_policy", "tools.terminal_tool"):
        spec = importlib.util.find_spec(name)
        if not spec or not spec.origin or not pathlib.Path(spec.origin).resolve().is_relative_to(root):
            raise ValueError("Import outside isolated source: " + name)
    import pytest
    print("Interpreter:", sys.version.split()[0], "pytest:", pytest.__version__)
except Exception as exc:
    print("DEPENDENCY/IMPORT BLOCK:", type(exc).__name__, str(exc), file=sys.stderr)
    sys.exit(1)
'
# First demonstrate the patched behavior with real upstream functions.
run_python -m pytest -q "$TEST" --junitxml="$WORK/patched.xml" 2>&1 | tee "$WORK/patched.log"
# Reverse ONLY the implementation in the disposable copy, keeping the test.
git apply --reverse --include=gateway/session_kanban.py "$PATCH"
set +e
run_python -m pytest -q "$TEST" -k 'test_kanban_terminal_workspace and glassbox' \
    --junitxml="$WORK/baseline.xml" 2>&1 | tee "$WORK/baseline.log"
BASELINE=${PIPESTATUS[0]}
set -e
# A dependency/import/collection error is not proof of the original bug.
[[ "$BASELINE" = 1 ]]
run_python - "$WORK/patched.xml" "$WORK/baseline.xml" <<'PY'
import sys
import xml.etree.ElementTree as ET
try:
    patched, baseline = (ET.parse(p).findall(".//testcase") for p in sys.argv[1:])
    if len(patched) != 6 or any(c.find(x) is not None for c in patched for x in ("failure", "error", "skipped")):
        raise ValueError("Expected six passing native patched tests")
    if len(baseline) != 2:
        raise ValueError("Expected exactly two unpatched Glassbox cases")
    for case in baseline:
        failure = case.find("failure")
        if (failure is None or case.find("error") is not None
                or "assert" not in (failure.text or "")
                or "TERMINAL_CWD" not in (failure.text or "")):
            raise ValueError("Baseline did not demonstrate the expected workspace assertion")
    print("PASS: native patched behavior and unpatched negative controls")
except Exception as exc:
    print("QUALIFICATION BLOCK:", str(exc), file=sys.stderr)
    sys.exit(1)
PY
echo "Native source regression only. Actual dispatched MacBook containment remains unverified."
echo "No production files, settings, tasks or services changed."
