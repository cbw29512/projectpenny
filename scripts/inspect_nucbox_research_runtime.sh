#!/usr/bin/env bash
# Read-only target inventory: identify the native Research admission boundary.
set -Eeuo pipefail
trap 'echo "ERROR: Research inventory failed at line $LINENO" >&2' ERR
test "$(uname -s)" = Linux
test "$#" = 0
test "$(id -u)" != 0

echo "=== HERMES EXECUTABLE AND CHECKOUT ==="
if command -v hermes >/dev/null 2>&1; then
    command -v hermes
else
    echo "Hermes executable not on PATH"
fi
if [ -d "$HOME/.hermes/hermes-agent" ]; then
    git -C "$HOME/.hermes/hermes-agent" rev-parse HEAD
else
    echo "Known Hermes checkout path not found"
fi

inventory() {
    local scope="$1" rows unit
    shift
    if ! rows="$(systemctl "$@" list-units --all --type=service --no-legend --plain --no-pager)"; then
        echo "$scope manager inventory unavailable"
        return 0
    fi
    echo "=== $scope SERVICE INVENTORY ==="
    while read -r unit _; do
        case "$unit" in
            *hermes*|*research*|*penny*|*ollama*|*colibri*)
                printf '\nUnit: %s\n' "$unit"
                # Exclude environment and ExecStart; these can contain secrets.
                systemctl "$@" show "$unit" -p LoadState -p ActiveState \
                    -p SubState -p MainPID -p FragmentPath -p DropInPaths
                ;;
        esac
    done <<< "$rows"
    echo "=== $scope REGISTERED UNIT FILES ==="
    if ! rows="$(systemctl "$@" list-unit-files --type=service --no-legend --no-pager)"; then
        echo "$scope unit-file inventory unavailable"
        return 0
    fi
    while read -r unit _; do
        case "$unit" in
            *hermes*|*research*|*penny*|*ollama*|*colibri*) printf '%s\n' "$unit" ;;
        esac
    done <<< "$rows"
}
inventory SYSTEM
inventory USER --user

echo "=== KNOWN RESEARCH PROFILE PATH ==="
if [ -f "$HOME/.hermes/profiles/penny-research/config.yaml" ]; then
    echo "Research profile config present; contents not read"
else
    echo "Known Research profile config not found"
fi

echo "=== OLLAMA RESIDENCY ==="
ollama ps
echo "=== INVENTORY COMPLETE — NO ADMISSION OR IDLE GUARANTEE ==="
