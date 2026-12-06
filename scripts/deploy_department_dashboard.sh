#!/usr/bin/env bash
# Operator-controlled deployment; test first, preserve prior kiosk, no AI restarts.
set -Eeuo pipefail
umask 077
trap 'echo "Department dashboard deployment stopped at line $LINENO" >&2' ERR
test "$(uname -s)" = Linux
test "$(whoami)" = spare
REPO=$(cd "$(dirname "$0")/.." && pwd)
APP=$(systemctl show penny-kiosk.service -p WorkingDirectory --value)
case "$APP" in /opt/penny/kiosk-command-center-*/app) ;; *) echo "Unexpected kiosk root"; exit 1;; esac
SERVICE_USER=$(systemctl show penny-kiosk.service -p User --value)
case "$SERVICE_USER" in ""|root|spare) ;; *) echo "Kiosk reader requires separate permission review"; exit 1;; esac
FEED=/var/lib/penny-telemetry/departments
BASE=http://127.0.0.1:18787
NODE=$(command -v node)
OLD=(command-center.html command-center.css command-center-state.mjs command-center-view.mjs command-center-monitor.mjs)
NEW=(research-state.mjs research-view.mjs)
API="$APP/penny/runtime/kiosk.py"
MODULE="$APP/penny/runtime/department_feed.py"
WORK=$(mktemp -d)
BACKUP=""
CHANGED=0
RESTARTED=0
SUCCESS=0
cleanup(){
    rc=$?
    set +e
    if [ "$CHANGED" = 1 ] && [ "$SUCCESS" = 0 ]; then
        echo "Restoring previous kiosk files" >&2
        sudo cp -p "$BACKUP/kiosk.py" "$API"
        for file in "${OLD[@]}"; do sudo cp -p "$BACKUP/$file" "$APP/kiosk/$file"; done
        for file in "${NEW[@]}"; do sudo rm -f "$APP/kiosk/$file"; done
        sudo rm -f "$MODULE"
        if [ "$RESTARTED" = 1 ]; then
            sudo systemctl restart penny-kiosk.service
            sudo systemctl restart hermes-kiosk-ui.service
        fi
    fi
    rm -rf "$WORK"
    exit "$rc"
}
trap cleanup EXIT

echo "=== Run regressions before touching live files ==="
cd "$REPO"
"$NODE" --test tests/*test.mjs
python3 -m unittest discover -s tests -p test_department_feed.py
python3 -m py_compile scripts/research_dashboard_run.py penny/runtime/department_feed.py
sudo -v
systemctl is-active --quiet penny-kiosk.service
systemctl is-active --quiet hermes-kiosk-ui.service
sudo test -f "$API"
sudo test ! -L "$API"
sudo test ! -e "$MODULE"
sudo test ! -L "$MODULE"
for file in "${NEW[@]}"; do
    sudo test ! -e "$APP/kiosk/$file"
    sudo test ! -L "$APP/kiosk/$file"
done
# Read exact deployed source and require all reviewed anchors before deployment.
sudo cat "$API" > "$WORK/kiosk.original"
python3 scripts/department_kiosk_patch.py "$WORK/kiosk.original" "$WORK/kiosk.staged"
for route in brains hermes; do curl -fsS --max-time 5 "$BASE/api/$route" > "$WORK/$route.before"; done
BACKUP=$(sudo mktemp -d /var/backups/penny-departments.XXXXXX)
sudo cp -p "$API" "$BACKUP/kiosk.py"
for file in "${OLD[@]}"; do
    target="$APP/kiosk/$file"
    sudo test -f "$target"
    sudo test ! -L "$target"
    sudo cp -p "$target" "$BACKUP/$file"
    route="$file"
    if [ "$file" = command-center.html ]; then route=command-center; fi
    curl -fsS --max-time 5 "$BASE/$route" > "$WORK/live-$file"
    sudo cmp -s "$BACKUP/$file" "$WORK/live-$file"
done
sudo cmp -s "$API" "$WORK/kiosk.original"
# Private feed directory: no permission widening on existing storage.
if ! sudo test -e "$FEED"; then
    sudo test ! -L "$FEED"
    sudo install -d -o spare -g "$(id -gn)" -m 0700 "$FEED"
fi
test ! -L "$FEED"
test "$(stat -c '%U:%a' "$FEED")" = spare:700
replace_live(){
    local target="$1" source="$2" next
    next=$(sudo mktemp "$target.stage.XXXXXX")
    sudo cp -p "$target" "$next"
    sudo tee "$next" < "$source" >/dev/null
    sudo mv -f "$next" "$target"
}
echo "=== Install read-only extension and dashboard ==="
CHANGED=1
sudo install -o root -g root -m 0644 "$REPO/penny/runtime/department_feed.py" "$MODULE"
for file in "${NEW[@]}"; do sudo install -o root -g root -m 0644 "$REPO/kiosk/$file" "$APP/kiosk/$file"; done
for file in "${OLD[@]}"; do replace_live "$APP/kiosk/$file" "$REPO/kiosk/$file"; done
replace_live "$API" "$WORK/kiosk.staged"
RESTARTED=1
sudo systemctl restart penny-kiosk.service
for attempt in $(seq 1 15); do
    if curl -fsS --max-time 3 "$BASE/api/brains" > "$WORK/brains.after" &&
       curl -fsS --max-time 3 "$BASE/api/hermes" > "$WORK/hermes.after"; then break; fi
    sleep 1
done
python3 - "$WORK" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
brains=json.loads((p/"brains.after").read_text())
hermes=json.loads((p/"hermes.after").read_text())
assert brains["schema"]=="penny-brain-health/v1"
assert "local" in brains and "mac" in brains and "research" in brains
assert hermes["connection"]=="connected"
assert "production" in hermes and "qc_exam" in hermes and "owner_escalations" in hermes
print("Existing telemetry and department fields present")
PY
for file in "${OLD[@]}" "${NEW[@]}"; do
    route="$file"
    if [ "$file" = command-center.html ]; then route=command-center; fi
    curl -fsS --max-time 5 "$BASE/$route" > "$WORK/live-$file"
    cmp -s "$REPO/kiosk/$file" "$WORK/live-$file"
done
sudo systemctl restart hermes-kiosk-ui.service
systemctl is-active --quiet hermes-kiosk-ui.service
SUCCESS=1
echo "Dashboard routes verified. Physical viewport and live evidence still require inspection."
echo "Rollback: $BACKUP"
