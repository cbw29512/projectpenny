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
# A clean environment excludes live profile variables, tokens and gateway sockets.
# Reuse existing dependencies without installing, updating, or writing to them.
run_python() {
    env -i PATH="$PATH" HOME="$WORK/home" HERMES_HOME="$WORK/hermes" \
        HERMES_KANBAN_HOME="$WORK/hermes" TMPDIR="$WORK/tmp" \
        PYTHONPATH="$WORK/source" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
        "$PYTHON" "$@"
}
# The installed runtime lacks pytest. Exercise the same real upstream
# functions using the standard-library probe; never modify the live venv.
PROBE="$ROOT/scripts/native_glassbox_probe.py"
cp "$PROBE" "$WORK/source/penny_native_probe.py"
for case in glassbox-conflict glassbox-default ssh docker local missing; do
    run_python "$WORK/source/penny_native_probe.py" "$case" 2>&1 | tee -a "$WORK/patched.log"
done
git apply --reverse --include=gateway/session_kanban.py "$PATCH"
for case in glassbox-conflict glassbox-default; do
    # An expected mismatch is a negative control, not an ERR trap.
    if run_python "$WORK/source/penny_native_probe.py" "$case" 2>&1 | tee -a "$WORK/baseline.log"; then
        echo "ERROR: unpatched Glassbox unexpectedly passed ($case)" >&2
        exit 1
    else
        STATUS=("${PIPESTATUS[@]}")
        [[ "${STATUS[0]}" = 3 && "${STATUS[1]}" = 0 ]]
    fi
    echo "PASS: expected unpatched workspace mismatch ($case)"
done
echo "PASS: six native patched probes and two unpatched negative controls"
echo "Note: upstream pytest suite was not run by this dependency-free probe."
echo "Native source regression only. Actual dispatched MacBook containment remains unverified."
echo "No production files, settings, tasks or services changed."
