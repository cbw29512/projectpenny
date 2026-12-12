#!/usr/bin/env bash
# One owner-approved P01 run. Hermes is the sole task dispatcher.
# Install this exact script and its two helpers in a root-owned directory.
set -Eeuo pipefail
umask 077
STEP=preflight
trap 'echo "ERROR: P01 stopped at $STEP (line $LINENO)" >&2' ERR
test "$(id -u)" = 0
test "$#" = 1 || test "$#" = 2
MODE="${2:-initial}"
case "$MODE" in
    initial) RELEASE=release ;;
    recover-run18|recover-run19) RELEASE="$MODE" ;;
    *) exit 2 ;;
esac
OWNER="$1"
test "$OWNER" = spare
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
for f in "$ROOT" "$ROOT/run_p01_detached.sh" "$ROOT/p01_owner_release.py" "$ROOT/p01_supervised_resource_window.sh"; do
    test "$(stat -c %u "$f")" = 0
    mode="$(stat -c %a "$f")"
    (( (8#$mode & 0022) == 0 ))
    test ! -L "$f"
done
QC=penny-qc-proxy.service
APPROVAL=4ed9374e1eb9a9a67dada3a32500d3d54fe4bd3d8aef7386873c5779493c8092
test "$(sha256sum /etc/penny-qc/activation.json | cut -d' ' -f1)" = "$APPROVAL"
cmp -s /etc/systemd/system/"$QC" /opt/penny/qc/units/production.service
test "$(systemctl show "$QC" -p ActiveState --value)" = inactive
test "$(systemctl show "$QC" -p UnitFileState --value)" = disabled
test -z "$(systemctl show "$QC" -p DropInPaths --value)"
USER_HOME="$(getent passwd "$OWNER" | cut -d: -f6)"
test "$USER_HOME" = /home/spare
RUNTIME="/run/user/$(id -u "$OWNER")"
test -S "$RUNTIME/bus"
STATE=/var/lib/penny-p01-pilot
test ! -L "$STATE"
install -d -m 0700 "$STATE"
test "$(stat -c %u "$STATE")" = 0
exec 9>"$STATE/lock"
flock -n 9
if [ "$MODE" != initial ]; then
    PRIOR_STATE="$STATE"
    RECOVERY_STATE="$STATE/recovery-18"
    if [ "$MODE" = recover-run19 ]; then
        test ! -e "$STATE/verified-pass.json"
        PRIOR_STATE="$STATE/recovery-18"
        RECOVERY_STATE="$STATE/recovery-19"
        test ! -L "$PRIOR_STATE"
        test "$(stat -c %u "$PRIOR_STATE")" = 0
    fi
    test -f "$PRIOR_STATE/release-attempted"
    test ! -e "$PRIOR_STATE/verified-pass.json"
    python3 - "$PRIOR_STATE/status.json" <<'PYTHON'
import json,sys
r=json.load(open(sys.argv[1]))
if (r["task_id"],r["status"],r["assignee"],r["current_run_id"])!=("t_15b3dc44","blocked","penny",None):
    raise SystemExit("Prior pilot is not in observed failed state")
PYTHON
    STATE="$RECOVERY_STATE"
    test ! -L "$STATE"
    install -d -m 0700 "$STATE"
    test "$(stat -c %u "$STATE")" = 0
fi
# A lost response from native release is an uncertain mutation: never replay it.
test ! -e "$STATE/release-attempted"
test ! -e "$STATE/verified-pass.json"
as_owner() {
    runuser -u "$OWNER" -- env HOME="$USER_HOME" XDG_RUNTIME_DIR="$RUNTIME" \
        DBUS_SESSION_BUS_ADDRESS="unix:path=$RUNTIME/bus" "$@"
}
mac() {
    as_owner /usr/bin/ssh -T -i "$USER_HOME/.ssh/penny_macbook_ed25519" \
        -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
        -o ConnectTimeout=10 -o ServerAliveInterval=10 -o ServerAliveCountMax=2 \
        chriswilson@192.168.50.59 \
        "cd \"\$HOME/.hermes/hermes-agent\" && \"\$HOME/.hermes/installs/8678263d2fed4b64/environments/dfcc2aed460c447cb7bf83f457d158f0/venv/bin/python\" -B - $1" \
        <"$ROOT/p01_owner_release.py"
}
STEP="initial native card readback"
mac status >"$STATE/status.json"
python3 - "$STATE/status.json" <<'PY'
import json, sys
row=json.load(open(sys.argv[1]))
if (row["task_id"],row["status"],row["assignee"],row["current_run_id"]) != ("t_15b3dc44","blocked","penny",None):
    raise SystemExit("P01 is not in its initial held state")
PY
CONTROL="$(mktemp -d /run/penny-p01-control.XXXXXXXX)"
chmod 0755 "$CONTROL"
guard_pid=
qc_owned=0
cleanup() {
    rc=$?
    trap - EXIT INT TERM
    # Stop only QC started by this run, then allow the existing guard to clean up.
    if [ "$qc_owned" = 1 ]; then
        systemctl stop "$QC" || rc=1
    fi
    if [ "$(systemctl show "$QC" -p ActiveState --value)" = inactive ] &&
       [ "$(systemctl show "$QC" -p UnitFileState --value)" = disabled ]; then
        touch "$CONTROL/stop"
        if [ -n "$guard_pid" ]; then wait "$guard_pid" || rc=1; fi
        rm -f "$CONTROL/stop"
        rmdir "$CONTROL" || rc=1
    else
        echo "QC shutdown unconfirmed; admission hold retained." >&2
        rc=1
    fi
    echo "P01 supervisor exit=$rc; evidence $STATE"
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
STEP="hold competing inference"
as_owner /bin/bash "$ROOT/p01_supervised_resource_window.sh" -- /bin/bash -c '
    echo P01_GUARD_READY
    until test -e "$1/stop"; do sleep 1; done
' guard "$CONTROL" >"$STATE/resource-window.log" 2>&1 &
guard_pid=$!
for ((i=0;i<60;i++)); do
    kill -0 "$guard_pid"
    if grep -Fxq P01_GUARD_READY "$STATE/resource-window.log"; then break; fi
    sleep 1
done
grep -Fxq P01_GUARD_READY "$STATE/resource-window.log"
cat "$STATE/resource-window.log"
STEP="start previously commissioned QC"
qc_owned=1
systemctl start "$QC"
# Allow the existing proxy to sample resident model; no diagnostic inference.
for ((i=0;i<30;i++)); do
    if systemctl is-active --quiet "$QC"; then break; fi
    sleep 1
done
systemctl is-active --quiet "$QC"
sleep 3
kill -0 "$guard_pid"
STEP="release exactly one native card"
date -u +%FT%TZ >"$STATE/release-attempted"
mac "$RELEASE" | tee "$STATE/release.json"
STEP="observe existing native lifecycle"
# Bounded observation only. Native Hermes handles corrections and retries.
deadline=$((SECONDS+5400))
while ((SECONDS<deadline)); do
    kill -0 "$guard_pid"
    mac status >"$STATE/status.tmp"
    mv -f "$STATE/status.tmp" "$STATE/status.json"
    cat "$STATE/status.json"
    status="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["status"])' "$STATE/status.json")"
    case "$status" in
        done)
            python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); assert r["verified_pass"] is True and len(r["receipt_sha256"])==64' "$STATE/status.json"
            cp "$STATE/status.json" "$STATE/verified-pass.json"
            echo "P01 VERIFIED INDEPENDENT QC PASS"
            exit 0 ;;
        blocked|archived|triage)
            echo "P01 requires intervention: $status; no automatic re-release" >&2
            exit 1 ;;
        ready|running|review|todo|scheduled) ;;
        *) echo "Unknown native status: $status" >&2; exit 1 ;;
    esac
    sleep 15
done
echo "P01 observation deadline reached; no retry or acceptance inferred" >&2
exit 1
