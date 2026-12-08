#!/usr/bin/env bash
# Provision or restore the dedicated QC unit; never start/enable it.
set -Eeuo pipefail
umask 077
trap 'echo "ERROR: QC provisioning failed at line $LINENO" >&2' ERR
test "$(uname -s)" = Linux
test "$(id -u)" = 0
APP=/opt/penny/qc
ETC=/etc/penny-qc
NAME=penny-qc-proxy.service
UNIT=/etc/systemd/system/$NAME
HELD="$APP/units/held.service"
PROD="$APP/units/production.service"
test "$#" -ge 1
action="$1"
shift
protected() {
    test -f "$1" && test ! -L "$1"
    test "$(stat -c %u -- "$1")" = 0
    test "$(stat -c %h -- "$1")" = 1
    local mode
    mode="$(stat -c %a -- "$1")"
    (( (8#$mode & 0022) == 0 ))
}
for dir in "$APP" "$APP/units" "$ETC"; do
    test -d "$dir" && test ! -L "$dir"
    test "$(stat -c %u -- "$dir")" = 0
    mode="$(stat -c %a -- "$dir")"
    (( (8#$mode & 0022) == 0 ))
done
for file in "$HELD" "$PROD" "$UNIT" "$ETC/proxy.json" "$ETC/token"; do
    protected "$file"
done
test "$(stat -c %a "$ETC/token")" = 600
# Serialize operator changes to this dedicated deployment only.
test ! -L "$ETC/.provision.lock"
exec 9>"$ETC/.provision.lock"
flock -n 9
systemctl daemon-reload
test "$(systemctl show "$NAME" -p FragmentPath --value)" = "$UNIT"
test -z "$(systemctl show "$NAME" -p DropInPaths --value)"
test "$(systemctl show "$NAME" -p ActiveState --value)" = inactive
test "$(systemctl show "$NAME" -p UnitFileState --value)" = disabled
listeners="$(ss -H -ltn 'sport = :18883')"
test -z "$listeners"
# Replace the file atomically in the existing unit directory, not a second unit.
replace_unit() {
    local temporary
    temporary="$(mktemp /etc/systemd/system/.penny-qc-unit.XXXXXX)"
    if ! install -m 0644 "$1" "$temporary" || ! mv -fT "$temporary" "$UNIT"; then
        rm -f -- "$temporary"
        return 1
    fi
}
if [ "$action" = rollback ]; then
    test "$#" = 0
    # Idempotently recover a held unit after an interrupted rollback.
    if ! cmp -s "$UNIT" "$PROD"; then cmp -s "$UNIT" "$HELD"; fi
    replace_unit "$HELD"
    systemctl daemon-reload
    cmp -s "$UNIT" "$HELD"
    test "$(systemctl show "$NAME" -p ActiveState --value)" = inactive
    rm -f -- "$ETC/activation.json" "$ETC/semantic-report.jsonl"
    echo "QC HELD — disabled; production credentials removed; original evidence retained."
    exit 0
fi
test "$action" = provision && test "$#" = 1
cmp -s "$UNIT" "$HELD"
for name in activation.json semantic-report.jsonl; do
    test ! -e "$ETC/$name" && test ! -L "$ETC/$name"
done
# Input directory is a root-controlled private export from independent review.
BUNDLE="$1"
test "${BUNDLE:0:1}" = /
test -d "$BUNDLE" && test ! -L "$BUNDLE"
test "$(stat -c %u "$BUNDLE")" = 0
test "$(stat -c %a "$BUNDLE")" = 700
for name in activation.json semantic-report.jsonl held_lifecycle.json target_resources.json reviewer_containment.json independent_model_acceptance.json; do
    protected "$BUNDLE/$name"
    test "$(stat -c %a "$BUNDLE/$name")" = 600
done
# Snapshot the private bundle into a root-controlled transaction directory.
WORK="$(mktemp -d "$ETC/.provision.XXXXXX")"
success=0
changed=0
cleanup() {
    rc=$?
    trap - EXIT
    if [ "$success" = 0 ]; then
        if [ "$changed" = 1 ]; then
            if ! replace_unit "$HELD" || ! systemctl daemon-reload; then
                echo "ERROR: restore held unit manually before activation" >&2
                exit 1
            fi
        fi
        rm -f -- "$ETC/activation.json" "$ETC/semantic-report.jsonl"
    fi
    rm -rf -- "$WORK"
    exit "$rc"
}
trap cleanup EXIT
for name in activation.json semantic-report.jsonl held_lifecycle.json target_resources.json reviewer_containment.json independent_model_acceptance.json; do
    install -m 0600 "$BUNDLE/$name" "$WORK/$name"
done
"$APP/venv/bin/python" -I -B - "$APP/app" "$WORK" <<'PY'
import logging
import sys
try:
    sys.path.insert(0, sys.argv[1])
    from penny.qc.activation_bundle import validate_bundle
    validate_bundle(sys.argv[2], "/etc/penny-qc/proxy.json",
                    "/etc/penny-qc/token", sys.argv[1] + "/penny/qc")
except Exception as exc:
    logging.error("QC bundle refused (%s)", type(exc).__name__)
    raise SystemExit(1)
PY
install -m 0600 "$WORK/activation.json" "$ETC/activation.json"
install -m 0600 "$WORK/semantic-report.jsonl" "$ETC/semantic-report.jsonl"
changed=1
replace_unit "$PROD"
systemd-analyze verify "$UNIT"
systemctl daemon-reload
test "$(systemctl show "$NAME" -p FragmentPath --value)" = "$UNIT"
test -z "$(systemctl show "$NAME" -p DropInPaths --value)"
test "$(systemctl show "$NAME" -p ActiveState --value)" = inactive
test "$(systemctl show "$NAME" -p UnitFileState --value)" = disabled
success=1
echo "QC PRODUCTION PROVISIONED — stopped and disabled; live commissioning still required."
