#!/usr/bin/env bash
# Owner-invoked only. Update the existing user-owned screen; leave AI services alone.
set -Eeuo pipefail
umask 077
trap 'echo "Dashboard deployment stopped at line $LINENO" >&2' ERR
test "$(uname -s)" = Linux
test "$(id -u)" != 0
test "$#" = 2
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
APP="$HOME/.local/share/penny-command-center"
SERVICE=penny-command-center.service
DISPLAY_SERVICE=penny-animation-kiosk.service
DISPLAY_ATTEMPT=0
WORK="$(mktemp -d "$HOME/penny-screen-release.XXXXXXXX")"
echo "Evidence directory: $WORK"
exec 9>"$HOME/.penny-command-center-deploy.lock"
flock -n 9
systemctl --user is-active --quiet "$SERVICE"
PID="$(systemctl --user show "$SERVICE" -p MainPID --value)"
# Bind to the process that actually serves the inspected dashboard.
python3 - "$APP" "$PID" <<'PY'
import sys
from pathlib import Path
root=Path(sys.argv[1]).resolve(strict=True)
proc=Path("/proc")/str(int(sys.argv[2]))
cwd=(proc/"cwd").resolve(strict=True)
args=(proc/"cmdline").read_bytes().split(b"\0")
if not any((cwd/Path(arg.decode())).resolve()==root/"studio/server.py"
           for arg in args[1:] if arg and not arg.startswith(b"-")):
    raise SystemExit("Active server command does not match the inspected dashboard")
PY
# The physical kiosk is a separate system service, not the user API service.
# Verify the observed Cage launch command before requesting sudo or changing files.
display_pid() {
    systemctl is-active --quiet "$DISPLAY_SERVICE" || return 1
    local pid
    pid="$(systemctl show "$DISPLAY_SERVICE" -p MainPID --value)" || return 1
    python3 - "$pid" <<'PY'
import logging
from pathlib import Path
import sys
try:
    pid = int(sys.argv[1])
    if pid <= 0:
        raise ValueError("No kiosk process")
    args = (Path("/proc")/str(pid)/"cmdline").read_bytes().split(b"\0")
    if (Path(args[0].decode()).name != "cage"
            or b"--kiosk" not in args or b"http://127.0.0.1:8788/" not in args
            or b"/snap/bin/chromium" not in args):
        raise ValueError("Unexpected display process")
    print(pid)
except Exception as exc:
    logging.error("Kiosk identity unavailable (%s)", type(exc).__name__)
    raise SystemExit(1)
PY
}
OLD_DISPLAY_PID="$(display_pid)"
sudo -v
echo "=== Recompute exact public report, no inference ==="
python3 -B "$REPO/scripts/export_qc_qualification.py" --report "$1" --config "$2" > "$WORK/qualification.json"
python3 -B "$REPO/scripts/stage_active_command_center.py" nucbox --root "$APP" \
    --summary "$WORK/qualification.json" --output "$WORK/stage" > "$WORK/files.json"
curl -fsS --max-time 8 http://127.0.0.1:8788/api/status > "$WORK/before.json"
echo "=== Validate and back up existing screen ==="
python3 -B "$REPO/scripts/active_screen_install.py" install "$APP" "$WORK"
SUCCESS=0
rollback() {
    rc=$?
    if [ "$SUCCESS" = 0 ]; then
        echo "Restoring prior screen" >&2
        python3 -B "$REPO/scripts/active_screen_install.py" restore "$APP" "$WORK" || echo "Manual recovery required: $WORK" >&2
        systemctl --user restart "$SERVICE" || true
        if [ "$DISPLAY_ATTEMPT" = 1 ]; then
            sudo systemctl restart "$DISPLAY_SERVICE" || echo "Display recovery required" >&2
        fi
    fi
    exit "$rc"
}
trap rollback EXIT
systemctl --user restart "$SERVICE"
READY=0
for attempt in $(seq 1 15); do
    if curl -fsS --max-time 8 http://127.0.0.1:8788/api/status > "$WORK/after.json"; then READY=1; break; fi
    sleep 1
done
test "$READY" = 1
python3 - "$WORK/after.json" <<'PY'
import json,sys
with open(sys.argv[1]) as stream:
    data=json.load(stream)
assert data["operations"]["schema"]==1
assert "services" in data["operations"]
q=data["company_metrics"]["qualification"]
assert q["correct"]==q["case_count"]==100
assert q["production_authorized"] is False
print("Verified historical QC: 100/100; measured tokens:",q["input_tokens"],q["output_tokens"])
print("Existing service footer feed preserved")
PY
for route in / /app.js /style.css; do
    file="${route#/}"
    test -n "$file" || file=index.html
    curl -fsS --max-time 4 "http://127.0.0.1:8788$route" > "$WORK/served-$file"
    cmp "$WORK/served-$file" "$WORK/stage/web/$file"
done
curl -fsS --max-time 4 http://127.0.0.1:8788/studio >/dev/null
echo "=== Reload only the verified physical kiosk ==="
test "$(display_pid)" = "$OLD_DISPLAY_PID"
DISPLAY_ATTEMPT=1
sudo systemctl restart "$DISPLAY_SERVICE"
NEW_DISPLAY_PID=""
for attempt in $(seq 1 15); do
    if NEW_DISPLAY_PID="$(display_pid)" && [ "$NEW_DISPLAY_PID" != "$OLD_DISPLAY_PID" ]; then break; fi
    NEW_DISPLAY_PID=""
    sleep 1
done
test -n "$NEW_DISPLAY_PID"
curl -fsS --max-time 8 http://127.0.0.1:8788/ >/dev/null
SUCCESS=1
echo "OPERATIONS SCREEN API, ASSETS AND KIOSK PROCESS VERIFIED"
echo "Display PID: $OLD_DISPLAY_PID -> $NEW_DISPLAY_PID"
echo "Physical pixel/readability acceptance remains separate."
echo "Backups and deployment evidence: $WORK"
