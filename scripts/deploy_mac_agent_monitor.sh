#!/usr/bin/env bash
# Deploy the already-qualified read-only exporter; no inference or gateway restart.
set -Eeuo pipefail
umask 077
test "$(uname -s)" = Darwin
test "$(whoami)" = chriswilson
REV=70b9296426f5019d9e611dda8ea0e5ed9c3a435b
REPO="$HOME/Penny/qc-qualification.isukdG"
ROOT="$HOME/Penny/telemetry"
TARGET="$ROOT/activity_snapshot.py"
PY=/usr/bin/python3
test "$(git -C "$REPO" rev-parse "$REV^{commit}")" = "$REV"
test -f "$TARGET" && test ! -L "$TARGET"
for file in exam_transport.py agent_gateway_transport.py; do
    test ! -e "$ROOT/$file" && test ! -L "$ROOT/$file"
done
WORK=$(mktemp -d "$ROOT/.agent-stage.XXXXXX")
BACKUP=$(mktemp -d "$ROOT/.agent-backup.XXXXXX")
CHANGED=0
SUCCESS=0
cleanup() {
    rc=$?
    set +e
    if [ "$CHANGED" = 1 ] && [ "$SUCCESS" = 0 ]; then
        echo "[ERROR] Restoring original exporter" >&2
        cp -p "$BACKUP/activity_snapshot.py" "$TARGET"
        rm -f "$ROOT/exam_transport.py" "$ROOT/agent_gateway_transport.py"
    fi
    rm -rf "$WORK"
    exit "$rc"
}
trap cleanup EXIT
trap 'echo "[ERROR] Exporter deployment stopped at line $LINENO" >&2' ERR

echo "=== Stage qualified exporter ==="
cp -p "$TARGET" "$BACKUP/activity_snapshot.py"
git -C "$REPO" show "$REV:scripts/qc_telemetry_patch.py" > "$WORK/patch.py"
for file in exam_transport.py agent_gateway_transport.py; do
    git -C "$REPO" show "$REV:penny/qc/$file" > "$WORK/$file"
done
"$PY" "$WORK/patch.py" exporter "$BACKUP/activity_snapshot.py" "$WORK/activity_snapshot.py"

verify() {
    "$PY" - "$1" <<'PY'
import json
import sys
import logging
try:
    with open(sys.argv[1], "rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Exporter exceeded existing transport cap")
    data = json.loads(raw)
    assert data["source"] == "hermes-penny"
    assert set(data["agent_gateways"]) == {"penny", "qc"}
    assert "qc_exam" in data and "production" in data
    print("Gateways:", data["agent_gateways"])
    exam = data["qc_exam"]
    print("QC checkpoint:", None if exam is None else
          {k: exam[k] for k in ("state", "completed", "case_count", "correct")})
    print("Scheduler connected:", data["production"] is not None)
except Exception:
    logging.exception("Exporter verification failed")
    sys.exit(1)
PY
}

echo "=== Preflight with existing production modules ==="
PYTHONPATH="$ROOT" "$PY" "$WORK/activity_snapshot.py" > "$WORK/preflight.json"
verify "$WORK/preflight.json"

echo "=== Install with rollback ==="
cmp -s "$TARGET" "$BACKUP/activity_snapshot.py"
CHANGED=1
for file in exam_transport.py agent_gateway_transport.py; do
    install -m 600 "$WORK/$file" "$ROOT/$file"
done
NEXT=$(mktemp "$ROOT/.exporter.XXXXXX")
cp -p "$TARGET" "$NEXT"
cat "$WORK/activity_snapshot.py" > "$NEXT"
mv -f "$NEXT" "$TARGET"
"$PY" "$TARGET" > "$WORK/installed.json"
verify "$WORK/installed.json"
SUCCESS=1
echo "MAC EXPORTER VERIFIED"
echo "Backup: $BACKUP"
