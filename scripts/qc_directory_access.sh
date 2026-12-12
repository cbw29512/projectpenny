#!/usr/bin/env bash
# Source only: validate the root-managed path for an arbitrary DynamicUser.
qc_traversable() {
    local directory mode owner
    for directory in "$@"; do
        if [[ ! -d "$directory" || -L "$directory" ]]; then
            echo "QC directory missing or symlink: $directory" >&2
            return 1
        fi
        owner="$(stat -c %u -- "$directory")" || return 1
        mode="$(stat -c %a -- "$directory")" || return 1
        if [[ "$owner" != 0 ]] || ! (( (8#$mode & 0022) == 0 && (8#$mode & 0001) != 0 )); then
            echo "QC directory not root-controlled and traversable: $directory (uid=$owner mode=$mode)" >&2
            return 1
        fi
    done
}

# Explicitly create each component. Do not depend on implicit parent modes
# of install -d under the target's restrictive umask.
qc_make_app_tree() {
    local app="$1" directory
    for directory in "$app/app" "$app/app/penny" "$app/app/penny/qc"; do
        mkdir -m 0755 -- "$directory" || return 1
        if [[ "$(stat -c %a -- "$directory")" != 755 ]]; then
            echo "Unexpected QC application directory mode: $directory" >&2
            return 1
        fi
    done
}
