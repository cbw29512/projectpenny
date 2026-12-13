#!/usr/bin/env bash
# UI-only kiosk update: stage pinned static assets, preserve telemetry and AI services.
set -Eeuo pipefail
umask 077
test "$(uname -s)" = Linux
test "$(whoami)" = spare
# Require an explicit exact-head CI-qualified revision, not a floating branch.
[[ $# = 1 && "$1" =~ ^[0-9a-f]{40}$ ]] || { echo "Usage: $0 CI_QUALIFIED_COMMIT_SHA" >&2; exit 2; }
REV="$1"
APP=$(systemctl show penny-kiosk.service -p WorkingDirectory --value)
case "$APP" in /opt/penny/kiosk-command-center-*/app) ;; *) echo "Unexpected app directory"; exit 1;; esac
ASSETS=(command-center.html command-center.css command-center-state.mjs command-center-view.mjs command-center-monitor.mjs)
WORK=$(mktemp -d)
BACKUP=""
CHANGED=0
SUCCESS=0
RELOADED=0
cleanup() {
    rc=$?
    set +e
    if [ "$CHANGED" = 1 ] && [ "$SUCCESS" = 0 ]; then
        echo "[ERROR] Restoring prior kiosk assets" >&2
        for file in "${ASSETS[@]}"; do sudo cp -p "$BACKUP/$file" "$APP/kiosk/$file"; done
        if [ "$RELOADED" = 1 ]; then sudo systemctl restart hermes-kiosk-ui.service; fi
    fi
    rm -rf "$WORK"
    exit "$rc"
}
trap cleanup EXIT
trap 'echo "[ERROR] Kiosk UI installation stopped at line $LINENO" >&2' ERR
sudo -v
systemctl is-active --quiet penny-kiosk.service
systemctl is-active --quiet hermes-kiosk-ui.service
git -C "$WORK" init -q
git -C "$WORK" fetch --depth 1 https://github.com/cbw29512/projectpenny.git "$REV"
test "$(git -C "$WORK" rev-parse FETCH_HEAD)" = "$REV"
git -C "$WORK" checkout --detach FETCH_HEAD
# Refuse an older layout that does not contain the company UI.
grep -q 'id="research-ai-indicator"' "$WORK/kiosk/command-center.html"
grep -q 'id="company-owner-card"' "$WORK/kiosk/command-center.html"
# Existing imported modules must match the candidate: do not silently mix revisions.
for file in production-state.mjs production-board.css; do
    curl -fsS --max-time 4 "http://127.0.0.1:18787/$file" > "$WORK/live-$file"
    cmp -s "$WORK/live-$file" "$WORK/kiosk/$file" || {
        echo "Dependency mismatch: $file; refusing mixed deployment" >&2; exit 1;
    }
done
echo "=== Verify and back up current assets ==="
BACKUP=$(sudo mktemp -d /var/backups/penny-kiosk-layout.XXXXXX)
for file in "${ASSETS[@]}"; do
    sudo test -f "$APP/kiosk/$file"
    sudo test ! -L "$APP/kiosk/$file"
    sudo cp -p "$APP/kiosk/$file" "$BACKUP/$file"
    route="$file"
    if [ "$file" = command-center.html ]; then route=command-center; fi
    curl -fsS --max-time 4 "http://127.0.0.1:18787/$route" > "$WORK/live-$file"
    sudo cmp -s "$BACKUP/$file" "$WORK/live-$file"
    test -s "$WORK/kiosk/$file"
done
echo "=== Install verified static assets only ==="
CHANGED=1
for file in "${ASSETS[@]}"; do
    target="$APP/kiosk/$file"
    next=$(sudo mktemp "$target.stage.XXXXXX")
    sudo cp -p "$target" "$next"
    sudo tee "$next" < "$WORK/kiosk/$file" >/dev/null
    sudo mv -f "$next" "$target"
done
echo "=== Verify each served asset and existing telemetry ==="
for file in "${ASSETS[@]}"; do
    route="$file"
    if [ "$file" = command-center.html ]; then route=command-center; fi
    curl -fsS --max-time 4 "http://127.0.0.1:18787/$route" > "$WORK/live-$file"
    cmp -s "$WORK/live-$file" "$WORK/kiosk/$file"
done
curl -fsS --max-time 5 http://127.0.0.1:18787/api/hermes > "$WORK/hermes.json"
python3 - "$WORK/hermes.json" <<'PY'
import json,sys
with open(sys.argv[1]) as stream:
    row=json.load(stream)
assert row["connection"]=="connected"
assert {"penny","qc"} <= set(row["agent_gateways"]) <= {"penny","qc","research"}
print("Existing Penny and QC telemetry channels preserved")
print("Research gateway channel:", "present" if "research" in row["agent_gateways"] else "unavailable")
PY
echo "=== Reload fullscreen Chromium kiosk ==="
RELOADED=1
sudo systemctl restart hermes-kiosk-ui.service
systemctl is-active --quiet hermes-kiosk-ui.service
SUCCESS=1
echo "STATIC ASSETS VERIFIED — inspect physical display; company feeds are not commissioned"
echo "Installed revision: $REV"
echo "Backup: $BACKUP"
echo "=== Existing kiosk recovery configuration (read-only) ==="
systemctl show hermes-kiosk-ui.service -p ActiveState -p SubState -p UnitFileState -p Restart -p RestartUSec
systemctl show penny-kiosk.service -p ActiveState -p UnitFileState -p Restart
systemctl show penny-telemetry-pull.timer -p ActiveState -p UnitFileState -p NextElapseUSecRealtime
