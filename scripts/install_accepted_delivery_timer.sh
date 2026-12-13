#!/usr/bin/env bash
# Restore the existing artifact transfer timer as acceptance-only delivery.
# Hermes remains the sole task scheduler. No producer assignments are released.
set -Eeuo pipefail
umask 077
[[ $# -ge 1 && $# -le 5 && $1 =~ ^[0-9a-f]{40}$ ]]
REV="$1"
shift
# Preserve the original calculator-only invocation; all additional IDs
# must come from the owner, never automatic model-selected work.
if [[ $# = 0 ]]; then set -- t_195fa06f; fi
TASKS=("$@")
for task in "${TASKS[@]}"; do
    [[ "$task" =~ ^t_[a-f0-9]{8}$ ]]
    [[ "$task" != t_7ebe22d4 && "$task" != t_c25152fe ]]
done
[[ "$(printf '%s\n' "${TASKS[@]}" | sort -u | wc -l)" -eq "${#TASKS[@]}" ]]
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
[[ "$(uname -s)" = Linux && "$(id -un)" = spare ]]
[[ "$(git -C "$ROOT" rev-parse HEAD)" = "$REV" ]]
git -C "$ROOT" diff --quiet HEAD --
BASE="$HOME/.local/share/penny-accepted-delivery"
UNITS="$HOME/.config/systemd/user"
NAS=/srv/nas/Penny/Good
SERVICE=penny-artifact-sync.service
TIMER=penny-artifact-sync.timer
KEY="$HOME/.ssh/penny_macbook_ed25519"
PIN="$HOME/.ssh/known_hosts"
REMOTE_BASE=/Users/chriswilson/.local/share/penny-accepted-delivery
PY=/Users/chriswilson/.hermes/installs/8678263d2fed4b64/environments/dfcc2aed460c447cb7bf83f457d158f0/venv/bin/python
WORK="$(mktemp -d "$HOME/penny-delivery-install.XXXXXXXX")"
# Fresh immutable attempt; preserve earlier failed or successful evidence.
ATTEMPT="${WORK##*.}"
[[ "$ATTEMPT" =~ ^[A-Za-z0-9]{8}$ ]]
APP="$BASE/$REV-$ATTEMPT"
REMOTE_DIR="$REMOTE_BASE/$REV-$ATTEMPT"
REMOTE="$REMOTE_DIR/export_accepted_product.py"
echo "Private installation evidence: $WORK"
trap 'echo "Delivery installation stopped at line $LINENO; evidence: $WORK" >&2' ERR
[[ -d "$NAS" && "$(realpath -e "$NAS")" = "$NAS" && -w "$NAS" ]]
[[ -f "$KEY" && -f "$PIN" ]]
ssh-keygen -F 192.168.50.59 -f "$PIN" >/dev/null
# Require the existing timer to be stopped and disabled/absent. Never replace
# an active collector or a service with unreviewed drop-ins.
for unit in "$SERVICE" "$TIMER"; do
    state="$(systemctl --user show "$unit" -p ActiveState --value)"
    [[ "$state" = inactive || "$state" = failed ]]
    [[ -z "$(systemctl --user show "$unit" -p DropInPaths --value)" ]]
    fragment="$(systemctl --user show "$unit" -p FragmentPath --value)"
    [[ -z "$fragment" || "$fragment" = "$UNITS/$unit" ]]
    if [[ -e "$UNITS/$unit" || -L "$UNITS/$unit" ]]; then
        [[ -f "$UNITS/$unit" && ! -L "$UNITS/$unit" ]]
        cp -p -- "$UNITS/$unit" "$WORK/$unit.old"
    fi
done
enabled="$(systemctl --user is-enabled "$TIMER" 2>/dev/null || true)"
[[ "$enabled" = disabled || "$enabled" = not-found || -z "$enabled" ]]
mkdir -p -m 700 "$BASE" "$UNITS"
[[ "$(realpath -e "$BASE")" = "$BASE" ]]
[[ ! -e "$APP" && ! -L "$APP" ]]
mkdir -m 700 "$APP"
git -C "$ROOT" archive "$REV" penny scripts/export_accepted_product.py scripts/import_accepted_product.py scripts/deliver_accepted_product.py scripts/sync_accepted_products.py scripts/owner_alert_notifier.py scripts/verify_delivery_commissioning.py | tar -x -C "$APP"
test -z "$(find "$APP" ! -type d ! -type f -print)"
/usr/bin/python3 -I -B -m py_compile "$APP/scripts/sync_accepted_products.py" "$APP/scripts/deliver_accepted_product.py"
# Reuse the already authorized pinned owner connection. The remote file is
# immutable by convention; no unqualified remote code or SSH config changes.
SSH=(/usr/bin/ssh -T -F /dev/null -i "$KEY" -o BatchMode=yes
    -o IdentitiesOnly=yes -o IdentityAgent=none -o StrictHostKeyChecking=yes
    -o "UserKnownHostsFile=$PIN" -o GlobalKnownHostsFile=/dev/null
    -o ClearAllForwardings=yes -o ForwardAgent=no -o ForwardX11=no
    -o UpdateHostKeys=no -o PermitLocalCommand=no -o ConnectTimeout=5
    -o ConnectionAttempts=1 chriswilson@192.168.50.59)
# A pending card cannot exercise the receipt import. Verify the exact
# installed receipt module before enabling a v2 timer, even when pending.
# The existing held-runtime installer owns changes to the MacBook package.
RECEIPT_HASH="$(sha256sum "$APP/penny/qc/nas_delivery_receipt.py" | cut -d ' ' -f 1)"
"${SSH[@]}" "set -eu; test -x '$PY'; test \"\$(/usr/bin/shasum -a 256 \$HOME/.hermes/hermes-agent/penny/qc/nas_delivery_receipt.py | cut -d ' ' -f 1)\" = '$RECEIPT_HASH'; '$PY' -I -B -c 'import sys; from pathlib import Path; sys.path.insert(0,str(Path.home()/\".hermes/hermes-agent\")); from penny.qc.nas_delivery_event import publish'"
HASH="$(sha256sum "$APP/scripts/export_accepted_product.py" | cut -d ' ' -f 1)"
"${SSH[@]}" "set -eu; umask 077; test -x '$PY'; mkdir -p '$REMOTE_BASE'; test ! -L '$REMOTE_BASE'; mkdir '$REMOTE_DIR'; cat > '$REMOTE'; test \"\$(/usr/bin/shasum -a 256 '$REMOTE' | cut -d ' ' -f 1)\" = '$HASH'; chmod 600 '$REMOTE'; '$PY' -I -B -m py_compile '$REMOTE'" < "$APP/scripts/export_accepted_product.py"
# A pending export cannot demonstrate owner-route readiness.
EVENT_HASH="$(sha256sum "$APP/penny/qc/nas_delivery_event.py" | cut -d ' ' -f 1)"
for name in owner_alert_notifier.py verify_delivery_commissioning.py; do
    helper_hash="$(sha256sum "$APP/scripts/$name" | cut -d ' ' -f 1)"
    remote_helper="$REMOTE_DIR/$name"
    "${SSH[@]}" "set -eu; umask 077; test ! -e '$remote_helper'; test ! -L '$remote_helper'; cat > '$remote_helper'; test \"\$(/usr/bin/shasum -a 256 '$remote_helper' | cut -d ' ' -f 1)\" = '$helper_hash'; chmod 600 '$remote_helper'" < "$APP/scripts/$name"
done
for task in "${TASKS[@]}"; do
    "${SSH[@]}" "'$PY' -I -B '$REMOTE_DIR/verify_delivery_commissioning.py' --task-id '$task' --receipt-sha256 '$RECEIPT_HASH' --event-sha256 '$EVENT_HASH'" | tee "$WORK/owner-route-preflight-$task.json"
done
/usr/bin/python3 -I -B - "$APP" "$NAS" "$PY" "$REMOTE" "$KEY" "$PIN" "${TASKS[@]}" <<'PY'
import json
from pathlib import Path
import re
import sys
app, root, python, exporter, key, pin, *tasks = sys.argv[1:]
# Recheck exact owner scope before persisting the private configuration.
if (not 1 <= len(tasks) <= 4 or len(set(tasks)) != len(tasks)
        or any(not re.fullmatch(r"t_[a-f0-9]{8}", task)
               or task in ("t_7ebe22d4", "t_c25152fe") for task in tasks)):
    raise ValueError("Invalid explicit delivery task scope")
config = {"schema":"penny.accepted-delivery-scope/v2","tasks":tasks,
          "root":root,"python":python,"exporter":exporter,
          "identity":key,"known_hosts":pin}
path = Path(app) / "delivery.json"
with path.open("x") as stream:
    json.dump(config, stream, sort_keys=True)
path.chmod(0o600)
PY
# First pass must prove the approved card is reachable and either pending or
# exactly delivered. No timer installation if the real transport fails.
/usr/bin/python3 -I -B "$APP/scripts/sync_accepted_products.py" --config "$APP/delivery.json" | tee "$WORK/first-pass.json"
cat > "$WORK/$SERVICE" <<EOF
[Unit]
Description=Penny independently accepted artifact transfer
[Service]
Type=oneshot
UMask=0077
NoNewPrivileges=yes
TimeoutStartSec=600
ExecStart=/usr/bin/python3 -I -B $APP/scripts/sync_accepted_products.py --config $APP/delivery.json
EOF
cat > "$WORK/$TIMER" <<'EOF'
[Unit]
Description=Retry verified Penny artifact delivery
[Timer]
OnStartupSec=60s
OnUnitInactiveSec=60s
Unit=penny-artifact-sync.service
[Install]
WantedBy=timers.target
EOF
systemd-analyze --user verify "$WORK/$SERVICE" "$WORK/$TIMER"
# Refuse a changed legacy unit or newly activated timer before replacing it.
for unit in "$SERVICE" "$TIMER"; do
    if [[ -f "$WORK/$unit.old" ]]; then
        cmp "$WORK/$unit.old" "$UNITS/$unit"
    else
        [[ ! -e "$UNITS/$unit" && ! -L "$UNITS/$unit" ]]
    fi
    if systemctl --user is-active --quiet "$unit"; then exit 1; fi
done
restore() {
    rc=$?
    trap - ERR
    set +e
    systemctl --user disable --now "$TIMER"
    systemctl --user stop "$SERVICE"
    for unit in "$SERVICE" "$TIMER"; do
        if [[ -f "$WORK/$unit.old" ]]; then
            install -m 0644 "$WORK/$unit.old" "$UNITS/$unit"
        else
            rm -f -- "$UNITS/$unit"
        fi
    done
    systemctl --user daemon-reload
    echo "Delivery activation failed; old disabled configuration restored or inspect $WORK" >&2
    exit "$rc"
}
trap restore ERR
for unit in "$SERVICE" "$TIMER"; do
    install -m 0644 "$WORK/$unit" "$UNITS/$unit"
done
systemctl --user daemon-reload
systemctl --user start "$SERVICE"
[[ "$(systemctl --user show "$SERVICE" -p Result --value)" = success ]]
systemctl --user enable --now "$TIMER"
systemctl --user is-active --quiet "$TIMER"
systemctl --user is-enabled "$TIMER"
trap - ERR
echo "ACCEPTANCE-ONLY ARTIFACT TIMER ACTIVE: $REV"
echo "No task released; existing accepted files and legacy backups preserved."
