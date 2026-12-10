#!/usr/bin/env bash
# Real pinned native DB/tool probe in a disposable checkout. No live writes.
set -Eeuo pipefail
umask 077
trap 'echo "Bound runtime qualification stopped at line $LINENO; retain evidence." >&2' ERR
PIN=a6d60eda2aa6d0bf59189a79647ca8e35600a141
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [[ $# != 2 ]]; then
    echo "Usage: $0 /absolute/hermes-source /absolute/hermes-runtime-python" >&2
    exit 2
fi
SOURCE="$1"
PY="$2"
REV="$(git -C "$ROOT" rev-parse HEAD)"
[[ "$REV" =~ ^[a-f0-9]{40}$ ]]
git -C "$ROOT" diff --quiet HEAD --
[[ "$SOURCE" = /* && "$PY" = /* && -x "$PY" ]]
git -C "$SOURCE" cat-file -e "$PIN^{commit}"
# macOS exposes /var through a symlink to /private/var. Resolve only the
# newly allocated disposable directory before passing paths to strict readers.
WORK="$(mktemp -d "${TMPDIR:-/tmp}/penny-bound-qualification.XXXXXXXX")"
WORK="$(cd -- "$WORK" && pwd -P)"
[[ "$WORK" = /* && -d "$WORK" ]]
mkdir -m 700 "$WORK/source" "$WORK/home" "$WORK/hermes" "$WORK/tmp"
echo "Private evidence: $WORK"
git -C "$SOURCE" archive "$PIN" | tar -x -C "$WORK/source"
cd "$WORK/source"
# Reproduce all three intended patches together, excluding superseded review patch.
bash "$ROOT/scripts/apply_isolated_native_patches.sh" "$WORK/source" \
    "$ROOT/patches/hermes-a6d60eda-glassbox-kanban-cwd.patch" \
    "$ROOT/patches/hermes-a6d60eda-compact-own-card-show.patch" \
    "$ROOT/patches/hermes-a6d60eda-penny-bound-runtime.patch"
# Qualify the exact client inventory that staging will install, rather than
# the entire repository package (which can hide missing dependencies).
"$PY" -I -B -c '
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
from bound_package_inventory import package_paths
print("\n".join(package_paths(Path(sys.argv[1]), sys.argv[2])))
' "$ROOT" "$REV" > "$WORK/client-files.txt"
CLIENT_FILES=()
while IFS= read -r name; do
    [[ "$name" =~ ^penny/(qc|runtime)/[A-Za-z0-9_]+\.py$ ]]
    CLIENT_FILES+=("$name")
done < "$WORK/client-files.txt"
[[ ${#CLIENT_FILES[@]} -gt 0 ]]
git -C "$ROOT" archive "$REV" "${CLIENT_FILES[@]}" | tar -x -C "$WORK/source"
# The remote fixture needs the target protocol handler only. This is not
# installed on MacBook; the Linux endpoint and its service stay excluded.
git -C "$ROOT" archive "$REV" penny/runtime/research_target.py | tar -x -C "$WORK/source"
printf '%s\n' "$REV" > "$WORK/penny-revision"
# Read the fixtures from the same Git object as the package, not from the
# working directory. Keep the existing fixture imports and filenames.
for name in native_bound_probe.py native_company_probe.py native_remote_company_probe.py; do
    git -C "$ROOT" show "$REV:scripts/$name" > "$WORK/source/$name"
done
git -C "$ROOT" show "$REV:tests/test_qc_p01_scripture_check.py" > "$WORK/source/test_qc_p01_scripture_check.py"
env -i PATH="$PATH" HOME="$WORK/home" HERMES_HOME="$WORK/hermes" \
    HERMES_KANBAN_HOME="$WORK/hermes" TMPDIR="$WORK/tmp" \
    PYTHONPATH="$WORK/source" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
    "$PY" "$WORK/source/native_bound_probe.py" 2>&1 | tee "$WORK/native.log"
mkdir -m 700 "$WORK/company-home" "$WORK/company-hermes"
env -i PATH="$PATH" HOME="$WORK/company-home" HERMES_HOME="$WORK/company-hermes" \
    HERMES_KANBAN_HOME="$WORK/company-hermes" TMPDIR="$WORK/tmp" \
    PYTHONPATH="$WORK/source" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
    "$PY" "$WORK/source/native_company_probe.py" 2>&1 | tee "$WORK/company.log"
mkdir -m 700 "$WORK/remote-company-home" "$WORK/remote-company-hermes"
env -i PATH="$PATH" HOME="$WORK/remote-company-home" HERMES_HOME="$WORK/remote-company-hermes" \
    HERMES_KANBAN_HOME="$WORK/remote-company-hermes" TMPDIR="$WORK/tmp" \
    PYTHONPATH="$WORK/source" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
    "$PY" "$WORK/source/native_remote_company_probe.py" 2>&1 | tee "$WORK/remote-company.log"
echo "Native source and disposable-board qualification passed."
echo "No live services, task state, profiles, or production policy changed."
echo "Actual worker containment and commissioning remain separate requirements."
