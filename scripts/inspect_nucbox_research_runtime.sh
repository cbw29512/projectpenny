#!/usr/bin/env bash
# Read-only target inventory: identify the native Research admission boundary.
set -Eeuo pipefail
trap 'echo "ERROR: Research inventory failed at line $LINENO" >&2' ERR
test "$(uname -s)" = Linux
test "$#" -le 1
test "$#" = 0 || test "$1" = --admission
if [ "$#" = 1 ]; then
    # No argument/environment dumps: expose only unit identity and known
    # execution markers, never the raw ExecStart value or cron payload.
    inspect_admission() {
        local scope="$1" rows unit raw
        shift
        echo "=== $scope TIMER INVENTORY ==="
        systemctl "$@" list-timers --all --full --no-pager
        echo "=== $scope POSSIBLE INFERENCE ENTRYPOINTS ==="
        rows="$(systemctl "$@" list-unit-files --type=service --no-legend --no-pager)"
        while read -r unit _; do
            case "$unit" in
                *hermes*|*research*|*penny*|*ollama*|*colibri*|*frigate*)
                    echo "Unit: $unit"
                    systemctl "$@" show "$unit" --full --no-pager \
                        -p ActiveState -p UnitFileState -p MainPID \
                        -p FragmentPath -p DropInPaths -p TriggeredBy -p Triggers
                    raw="$(systemctl "$@" show "$unit" -p ExecStart --value --full --no-pager)"
                    # Fixed vocabulary only; no raw command, path or secret printed.
                    for marker in hermes penny-research gateway cron kanban ollama colibri python curl inference; do
                        if [[ "$raw" == *"$marker"* ]]; then
                            printf 'Launch marker: %s\n' "$marker"
                        fi
                    done
                    ;;
            esac
        done <<< "$rows"
    }
    test "$(id -u)" != 0
    inspect_admission SYSTEM
    inspect_admission USER --user
    echo "=== RESEARCH PROFILE SCHEDULE FILES ==="
    for root in "$HOME/.hermes/cron" "$HOME/.hermes/profiles/penny-research/cron"; do
        if [ -d "$root" ]; then
            printf 'Schedule directory present: %s\n' "$root"
            # Report only known job-store filenames and aggregate JSON shape.
            for file in "$root/jobs.json" "$root/jobs.jsonl"; do
                if [ -f "$file" ] && [ ! -L "$file" ]; then
                    printf 'Schedule store present: %s (%s bytes)\n' "$file" "$(stat -c %s -- "$file")"
                fi
            done
        fi
    done
    echo "=== LOCAL HERMES SOURCE ENTRYPOINTS ==="
    if [ -d "$HOME/.hermes/hermes-agent" ]; then
        git -C "$HOME/.hermes/hermes-agent" rev-parse HEAD
        # Search code filenames, not matched source lines or user configuration.
        git -C "$HOME/.hermes/hermes-agent" grep -l -E \
            'def (run_conversation|run_job|execute_job|dispatch_worker|spawn_worker|run_proposal_turn)\(' \
            -- '*.py' || test "$?" = 1
    fi
    echo "=== OLLAMA RESIDENCY ==="
    ollama ps
    echo "=== ADMISSION INVENTORY COMPLETE — NOT A GPU LEASE ==="
    exit 0
fi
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
                systemctl "$@" show "$unit" --full --no-pager -p LoadState -p ActiveState \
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
