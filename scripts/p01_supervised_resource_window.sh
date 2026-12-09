#!/usr/bin/env bash
# Hold known NucBox inference entrypoints for one owner-supervised QC window.
# No scheduler, model switch, permanent unit edit, or claim of a global GPU lease.
set -Eeuo pipefail
umask 077
test "$(uname -s)" = Linux
test "$(id -u)" != 0
test "${1:-}" = --
shift
test "$#" -gt 0
RUNTIME="${XDG_RUNTIME_DIR:?Run as the existing NucBox user}"
test "$(realpath -- "$RUNTIME")" = "/run/user/$(id -u)"
test "$(stat -c %u "$RUNTIME")" = "$(id -u)"
test ! -L "$RUNTIME/penny-qc-pilot.lock"
exec 9>"$RUNTIME/penny-qc-pilot.lock"
flock -n 9
QC=penny-qc-proxy.service
test "$(systemctl show "$QC" -p ActiveState --value)" = inactive
test "$(systemctl show "$QC" -p UnitFileState --value)" = disabled
WORK="$(mktemp -d "$RUNTIME/penny-qc-pilot.XXXXXXXX")"
PERMIT="$WORK/research-admitted"
# A non-trigger, false condition prevents new systemd starts in this window.
# PocketGenesis publisher and telemetry/backup services are not changed.
UNITS=(hermes-gateway.service colibri-qwen30b.service penny-inference.service)
FILES=()
DIRS=()
cleanup() {
    rc=$?
    trap - EXIT
    # Never reopen competing admission while this pilot's QC is still live.
    # Require positive inactive/disabled readback. A failed systemctl query
    # must never be interpreted as evidence that QC stopped.
    local active enabled
    if active="$(systemctl show "$QC" -p ActiveState --value)" &&
       enabled="$(systemctl show "$QC" -p UnitFileState --value)" &&
       [ "$active" = inactive ] && [ "$enabled" = disabled ]; then
        for file in "${FILES[@]}"; do
            rm -f -- "$file" || rc=1
        done
        for dir in "${DIRS[@]}"; do rmdir -- "$dir" 2>/dev/null || true; done
        systemctl --user daemon-reload || rc=1
        rmdir -- "$WORK" || rc=1
    else
        echo "QC is not stopped/disabled; temporary admission hold retained: $WORK" >&2
        echo "Stop/disable only $QC before removing the temporary hold." >&2
        printf 'Retained condition files: %s\n' "${FILES[@]}" >&2
        rc=1
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
test ! -e "$PERMIT"
for unit in "${UNITS[@]}"; do
    test "$(systemctl --user show "$unit" -p LoadState --value)" = loaded
    test "$(systemctl --user show "$unit" -p ActiveState --value)" = inactive
    test "$(systemctl --user show "$unit" -p MainPID --value)" = 0
    dir="$RUNTIME/systemd/user/$unit.d"
    file="$dir/99-penny-p01-pilot.conf"
    if [ ! -d "$dir" ]; then
        mkdir -p -- "$dir"
        DIRS+=("$dir")
    fi
    test ! -L "$dir"
    test ! -e "$file" && test ! -L "$file"
    (set -o noclobber; printf '[Unit]\nConditionPathExists=%s\n' "$PERMIT" >"$file")
    FILES+=("$file")
done
systemctl --user daemon-reload
for unit in "${UNITS[@]}"; do
    test "$(systemctl --user show "$unit" -p ActiveState --value)" = inactive
    test "$(systemctl --user show "$unit" -p MainPID --value)" = 0
    conditions="$(systemctl --user show "$unit" -p Conditions --value)"
    grep -Fq -- "$PERMIT" <<<"$conditions"
done
test ! -e "$PERMIT"
jobs="$(systemctl --user list-jobs --no-legend --no-pager)"
for unit in "${UNITS[@]}"; do
    if grep -Fq -- "$unit" <<<"$jobs"; then
        echo "Competing unit has a queued job: $unit" >&2
        exit 1
    fi
done
export PENNY_QC_PILOT_WINDOW="$WORK"
echo "P01 TEMPORARY SYSTEMD ADMISSION HOLD ACTIVE"
ollama ps
echo "Owner must not launch other direct Ollama clients during this supervised window."
# Command must stop/disable its QC instance before returning. Existing
# provision/commission tooling still requires actual approved evidence.
"$@"
