#!/usr/bin/env bash
# Install the previously qualified UI and collector/API extension on NucBox.
set -Eeuo pipefail
umask 077
test "$(uname -s)" = Linux
test "$(whoami)" = spare
REV=70b9296426f5019d9e611dda8ea0e5ed9c3a435b
APP=$(systemctl show penny-kiosk.service -p WorkingDirectory --value)
case "$APP" in /opt/penny/kiosk-command-center-*/app) ;; *) echo "Unexpected app directory"; exit 1;; esac
COL=/usr/local/libexec/penny-telemetry-pull.py
API="$APP/penny/runtime/kiosk_hermes.py"
WORK=$(mktemp -d)
BACKUP=""
CHANGED=0
SUCCESS=0
UI_ATTEMPT=0
ASSETS=(command-center-state.mjs command-center-monitor.mjs command-center.html production-monitor.mjs production.html)
cleanup() {
    rc=$?
    set +e
    if [ "$CHANGED" = 1 ] && [ "$SUCCESS" = 0 ]; then
        echo "[ERROR] Restoring NucBox collector and dashboard" >&2
        sudo cp -p "$BACKUP/collector.py" "$COL"
        sudo cp -p "$BACKUP/api.py" "$API"
        for file in "${ASSETS[@]}"; do
            sudo cp -p "$BACKUP/$file" "$APP/kiosk/$file"
        done
        for file in exam_transport.py agent_gateway_transport.py; do
            sudo rm -f "/usr/local/libexec/$file" "$APP/penny/runtime/$file"
        done
        sudo systemctl restart penny-kiosk.service
        if [ "$UI_ATTEMPT" = 1 ]; then sudo systemctl restart hermes-kiosk-ui.service; fi
    fi
    rm -rf "$WORK"
    exit "$rc"
}
trap cleanup EXIT
trap 'echo "[ERROR] NucBox deployment stopped at line $LINENO" >&2' ERR
sudo -v
systemctl is-active --quiet penny-kiosk.service
systemctl is-active --quiet hermes-kiosk-ui.service
for dir in /usr/local/libexec "$APP/penny/runtime"; do
    for file in exam_transport.py agent_gateway_transport.py; do
        sudo test ! -e "$dir/$file"
        sudo test ! -L "$dir/$file"
    done
done
echo "=== Fetch exact qualified release ==="
git -C "$WORK" init -q
git -C "$WORK" fetch --depth 1 https://github.com/cbw29512/projectpenny.git "$REV"
test "$(git -C "$WORK" rev-parse FETCH_HEAD)" = "$REV"
git -C "$WORK" checkout --detach FETCH_HEAD

echo "=== Backup and stage ==="
BACKUP=$(sudo mktemp -d /var/backups/penny-agent-monitor.XXXXXX)
sudo cp -p "$COL" "$BACKUP/collector.py"
sudo cp -p "$API" "$BACKUP/api.py"
sudo cat "$COL" > "$WORK/collector.original"
sudo cat "$API" > "$WORK/api.original"
python3 "$WORK/scripts/qc_telemetry_patch.py" collector "$WORK/collector.original" "$WORK/collector.staged"
python3 "$WORK/scripts/qc_telemetry_patch.py" api "$WORK/api.original" "$WORK/api.staged"
for file in "${ASSETS[@]}"; do
    sudo test -f "$APP/kiosk/$file"
    sudo test ! -L "$APP/kiosk/$file"
    sudo cp -p "$APP/kiosk/$file" "$BACKUP/$file"
done
sudo cmp -s "$COL" "$WORK/collector.original"
sudo cmp -s "$API" "$WORK/api.original"
for file in "${ASSETS[@]}"; do sudo cmp -s "$APP/kiosk/$file" "$BACKUP/$file"; done

# Preserve existing ownership and permissions when replacing protected files.
replace_live() {
    local target="$1" source="$2" next
    next=$(sudo mktemp "$target.stage.XXXXXX")
    sudo cp -p "$target" "$next"
    sudo tee "$next" < "$source" >/dev/null
    sudo mv -f "$next" "$target"
}

echo "=== Install narrow read-only telemetry extension ==="
CHANGED=1
for file in exam_transport.py agent_gateway_transport.py; do
    for dir in /usr/local/libexec "$APP/penny/runtime"; do
        sudo install -o root -g root -m 0644 "$WORK/penny/qc/$file" "$dir/$file"
    done
done
replace_live "$COL" "$WORK/collector.staged"
replace_live "$API" "$WORK/api.staged"
for file in "${ASSETS[@]}"; do replace_live "$APP/kiosk/$file" "$WORK/kiosk/$file"; done

echo "=== Refresh existing telemetry collector ==="
sudo systemctl start penny-telemetry-pull.service
sudo systemctl restart penny-kiosk.service

echo "=== Verify live API and both dashboard routes ==="
verify() {
    curl -fsS --max-time 4 http://127.0.0.1:18787/api/hermes > "$WORK/live.json" || return 1
    python3 - "$WORK/live.json" <<'PY' || return 1
import json
import sys
try:
    data = json.load(open(sys.argv[1]))
    assert data["connection"] == "connected"
    assert set(data["agent_gateways"]) == {"penny", "qc"}
    assert "qc_exam" in data
    print("Gateways:", data["agent_gateways"])
    print("QC:", data["qc_exam"])
    print("Scheduler connected:", data.get("production") is not None)
except Exception as exc:
    print("Live telemetry not verified:", type(exc).__name__, file=sys.stderr)
    sys.exit(1)
PY
    for route in command-center production; do
        curl -fsS --max-time 4 "http://127.0.0.1:18787/$route" > "$WORK/$route.html" || return 1
        grep -q 'id="qc-ai-indicator"' "$WORK/$route.html" || return 1
        if grep -q 'NUCBOX · QC AI' "$WORK/$route.html"; then return 1; fi
    done
    curl -fsS --max-time 4 http://127.0.0.1:18787/command-center-state.mjs > "$WORK/live-state.mjs" || return 1
    cmp -s "$WORK/live-state.mjs" "$WORK/kiosk/command-center-state.mjs" || return 1
}
VERIFIED=0
for attempt in $(seq 1 15); do
    if verify; then VERIFIED=1; break; fi
    sleep 1
done
test "$VERIFIED" = 1
echo "=== Reload physical kiosk display ==="
UI_ATTEMPT=1
sudo systemctl restart hermes-kiosk-ui.service
systemctl is-active --quiet hermes-kiosk-ui.service
SUCCESS=1
echo "NUCBOX MONITOR VERIFIED (API and routes; inspect physical screen)"
echo "Backup: $BACKUP"
