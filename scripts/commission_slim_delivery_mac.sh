#!/usr/bin/env bash
# Existing MacBook held-runtime qualification and owner notification in one
# maintenance window. No release, no new service, no guessed email address.
set -Eeuo pipefail
umask 077
[[ $# = 2 || $# = 3 ]]
REV="$1"
RECIPIENT="$2"
MODE="${3:---plan}"
[[ "$REV" =~ ^[0-9a-f]{40}$ && ( "$MODE" = --plan || "$MODE" = --apply ) ]]
[[ "$(uname -s)" = Darwin && "$(id -un)" = chriswilson ]]
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
[[ "$(git -C "$ROOT" rev-parse HEAD)" = "$REV" ]]
git -C "$ROOT" diff --quiet HEAD --
[[ "$(git -C "$ROOT" rev-parse --is-shallow-repository)" = false ]]
LIVE="$HOME/.hermes/hermes-agent"
PY="$HOME/.hermes/installs/8678263d2fed4b64/environments/dfcc2aed460c447cb7bf83f457d158f0/venv/bin/python"
TASK=t_195fa06f
WORK="$(mktemp -d "$HOME/penny-slim-commission.XXXXXXXX")"
echo "Private commissioning evidence: $WORK"
trap 'echo "Commissioning stopped at line $LINENO; preserve $WORK" >&2' ERR
[[ -x "$PY" && -d "$LIVE" ]]
# Use an isolated interpreter and exact checkout imports for all host tools.
runner() {
    "$PY" -I -B -c 'import runpy,sys; from pathlib import Path; p=sys.argv.pop(1); sys.path.insert(0,str(Path(p).parent)); runpy.run_path(p,run_name="__main__")' "$@"
}
runner "$ROOT/scripts/install_owner_alert_route.py" --recipient "$RECIPIENT" --include-done-task "$TASK" | tee "$WORK/owner-route-plan.json"
# The existing disposable probe emits its private canonical evidence path.
bash "$ROOT/scripts/qualify_native_bound_runtime.sh" "$LIVE" "$PY" 2>&1 | tee "$WORK/probe.log"
PROBE="$(sed -n 's/^Private evidence: //p' "$WORK/probe.log")"
[[ "$PROBE" = /* && -d "$PROBE" && "$PROBE" != *$'\n'* ]]
runner "$ROOT/scripts/stage_bound_install.py" --repo "$ROOT" --probe "$PROBE" \
    --live "$LIVE" --revision "$REV" --destination "$WORK/bundle" | tee "$WORK/stage.json"
if [[ "$MODE" = --plan ]]; then
    echo "PLAN READY: no runtime or task changes; qualified bundle $WORK/bundle"
    exit 0
fi
runner "$ROOT/scripts/install_bound_held.py" --repo "$ROOT" --probe "$PROBE" \
    --bundle "$WORK/bundle" --backup "$WORK/backup" --revision "$REV" \
    --owner-alert-recipient "$RECIPIENT" --owner-alert-task "$TASK" | tee "$WORK/install.json"
# Exact source and route verification after the gateway restart, no email.
RECEIPT_HASH="$(/usr/bin/shasum -a 256 "$ROOT/penny/qc/nas_delivery_receipt.py" | cut -d ' ' -f 1)"
EVENT_HASH="$(/usr/bin/shasum -a 256 "$ROOT/penny/qc/nas_delivery_event.py" | cut -d ' ' -f 1)"
runner "$ROOT/scripts/verify_delivery_commissioning.py" --task-id "$TASK" \
    --receipt-sha256 "$RECEIPT_HASH" --event-sha256 "$EVENT_HASH" | tee "$WORK/readback.json"
echo "MacBook source and owner route verified; no production release authorized."
