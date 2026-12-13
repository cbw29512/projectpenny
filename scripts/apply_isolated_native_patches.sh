#!/usr/bin/env bash
# Apply patches only to a fresh disposable archive, never the enclosing checkout.
set -Eeuo pipefail
umask 077
trap 'echo "Isolated patch application stopped at line $LINENO" >&2' ERR
if [[ $# -lt 2 ]]; then
    echo "Usage: $0 /absolute/disposable-source /absolute/patch [...]" >&2
    exit 2
fi
SOURCE="$(cd -- "$1" && pwd -P)"
shift
[[ "$SOURCE" != / && ! -e "$SOURCE/.git" && ! -L "$SOURCE/.git" ]]
# An archived source inside a Penny checkout is otherwise interpreted as a
# subdirectory of Penny. git apply can silently skip every patch in that case.
git init -q "$SOURCE"
[[ "$(git -C "$SOURCE" rev-parse --show-toplevel)" = "$SOURCE" ]]
for PATCH in "$@"; do
    [[ "$PATCH" = /* && -s "$PATCH" ]]
    git -C "$SOURCE" apply --check "$PATCH"
    git -C "$SOURCE" apply "$PATCH"
    # Check the reverse immediately, before subsequent patches touch the
    # same file. A successful forward check alone is not application proof.
    git -C "$SOURCE" apply --reverse --check "$PATCH"
    echo "Applied and reverse-verified: $(basename "$PATCH")"
done
