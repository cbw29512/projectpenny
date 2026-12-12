#!/usr/bin/env bash
# Exercise only the staged, disabled, inspection-held QC unit.
set -Eeuo pipefail
umask 077
trap 'echo "ERROR: held QC qualification failed at line $LINENO" >&2' ERR
test "$(uname -s)" = Linux
test "$(id -u)" = 0
test "$#" = 0
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT=penny-qc-proxy.service
FILE=/etc/systemd/system/$UNIT
APP=/opt/penny/qc
test -f "$FILE" && test ! -L "$FILE"
cmp -s "$FILE" "$ROOT/deployment/qc/$UNIT"
grep -Eq '^ExecStart=.* --qualification-only$' "$FILE"
for module in __init__ adapter_config common heartbeat request result ollama_transport proxy_http proxy_main proxy_protocol proxy_state semantic_adapter semantic_response activation_gate semantic_report semantic_exam semantic_exam_suites semantic_exam_cases exam_fixtures exam_runner exam_score review_error_metrics activation_bundle; do
    cmp -s "$APP/app/penny/qc/$module.py" "$ROOT/penny/qc/$module.py"
done
# Refresh the manager's view only; never restart unrelated units.
systemctl daemon-reload
test "$(systemctl show "$UNIT" -p FragmentPath --value)" = "$FILE"
test -z "$(systemctl show "$UNIT" -p DropInPaths --value)"
test "$(systemctl show "$UNIT" -p ActiveState --value)" = inactive
test "$(systemctl show "$UNIT" -p UnitFileState --value)" = disabled
test "$(systemctl show "$UNIT" -p Restart --value)" = on-failure
listeners="$(ss -H -ltn 'sport = :18883')"
test -z "$listeners"
# Own only this temporary activation; cleanup must stop it even on failure.
cleanup() {
    rc=$?
    trap - EXIT
    if ! systemctl stop "$UNIT"; then
        echo "ERROR: unable to stop dedicated QC unit; inspect manually" >&2
        exit 1
    fi
    exit "$rc"
}
trap cleanup EXIT
systemctl start "$UNIT"
"$APP/venv/bin/python" -I -B "$ROOT/scripts/qualify_held_qc_http.py"
pid="$(systemctl show "$UNIT" -p MainPID --value)"
[[ "$pid" =~ ^[1-9][0-9]*$ ]]
systemctl kill --kill-whom=main --signal=SIGKILL "$UNIT"
# Observe Restart=on-failure, rather than manually restarting the service.
recovered=0
for ((i=0;i<40;i++)); do
    newpid="$(systemctl show "$UNIT" -p MainPID --value)"
    if [[ "$newpid" =~ ^[1-9][0-9]*$ ]] && [ "$newpid" != "$pid" ] &&
        systemctl is-active --quiet "$UNIT"; then
        recovered=1
        break
    fi
    sleep 1
done
test "$recovered" = 1
"$APP/venv/bin/python" -I -B "$ROOT/scripts/qualify_held_qc_http.py"
systemctl stop "$UNIT"
test "$(systemctl show "$UNIT" -p ActiveState --value)" = inactive
test "$(systemctl show "$UNIT" -p UnitFileState --value)" = disabled
trap - EXIT
echo "HELD QC LIFECYCLE PASSED — stopped, disabled, no inspection authorized."
