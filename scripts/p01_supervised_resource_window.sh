#!/usr/bin/env bash
# Hold known NucBox inference entrypoints for one owner-supervised QC window.
# No scheduler, model switch, permanent unit edit, or claim of a global GPU lease.
set -Eeuo pipefail
umask 077
STEP="initial host checks"
trap 'echo "ERROR: resource window stopped at $STEP (line $LINENO)" >&2' ERR
test "$(uname -s)" = Linux
test "$(id -u)" != 0
test "${1:-}" = --
shift
test "$#" -gt 0
STEP="runtime directory"
RUNTIME="${XDG_RUNTIME_DIR:?Run as the existing NucBox user}"
test "$(realpath -- "$RUNTIME")" = "/run/user/$(id -u)"
test "$(stat -c %u "$RUNTIME")" = "$(id -u)"
test ! -L "$RUNTIME/penny-qc-pilot.lock"
exec 9>"$RUNTIME/penny-qc-pilot.lock"
STEP="acquire maintenance lock"
flock -n 9
STEP="QC held state"
QC=penny-qc-proxy.service
active="$(systemctl show "$QC" -p ActiveState --value)"
enabled="$(systemctl show "$QC" -p UnitFileState --value)"
printf "QC state: %s; startup: %s\n" "$active" "$enabled"
test "$active" = inactive
test "$enabled" = disabled
WORK="$(mktemp -d "$RUNTIME/penny-qc-pilot.XXXXXXXX")"
PERMIT="$WORK/research-admitted"
# A non-trigger, false condition prevents new systemd starts in this window.
# PocketGenesis publisher and telemetry/backup services are not changed.
UNITS=(hermes-gateway.service colibri-qwen30b.service penny-inference.service hermes-incubation.service hermes-repo-improver.service)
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
    STEP="preflight $unit"
    loaded="$(systemctl --user show "$unit" -p LoadState --value)"
    active="$(systemctl --user show "$unit" -p ActiveState --value)"
    pid="$(systemctl --user show "$unit" -p MainPID --value)"
    printf "%s: %s, %s, PID=%s\n" "$unit" "$loaded" "$active" "$pid"
    test "$loaded" = loaded
    test "$active" = inactive
    test "$pid" = 0
    STEP="create temporary condition for $unit"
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
STEP="reload user unit definitions"
systemctl --user daemon-reload
for unit in "${UNITS[@]}"; do
    STEP="verify installed condition for $unit"
    test "$(systemctl --user show "$unit" -p ActiveState --value)" = inactive
    test "$(systemctl --user show "$unit" -p MainPID --value)" = 0
    # DropInPaths is the supported loaded-unit property; some systemd
    # versions do not render the structured Conditions property with show.
    file="$RUNTIME/systemd/user/$unit.d/99-penny-p01-pilot.conf"
    dropins="$(systemctl --user show "$unit" -p DropInPaths --value)"
    grep -Fq -- "$file" <<<"$dropins"
    test "$(cat -- "$file")" = "$(printf '[Unit]\nConditionPathExists=%s' "$PERMIT")"
done
test ! -e "$PERMIT"
STEP="verify no queued competitor jobs"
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
STEP="supervised owner command"
"$@"
