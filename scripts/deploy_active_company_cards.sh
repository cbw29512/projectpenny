#!/usr/bin/env bash
# Update only the existing physical NucBox display and API. No AI service changes.
set -Eeuo pipefail
umask 077
trap 'echo "Production floor deployment stopped at line $LINENO" >&2' ERR
test "$(uname -s)" = Linux
test "$(id -u)" != 0
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
APP="$HOME/.local/share/penny-command-center"
PREVIOUS="$HOME/penny-screen-release.LhzGNH5E"
SERVICE=penny-command-center.service
DISPLAY_SERVICE=penny-animation-kiosk.service
WORK="$(mktemp -d "$HOME/penny-flex-floor.XXXXXXXX")"
echo "Evidence: $WORK"
exec 9>"$HOME/.penny-command-center-deploy.lock"
flock -n 9
CHECK="$REPO/scripts/verify_active_review_feed.py"
OLD_PID="$(python3 -B "$CHECK" pid nucbox "$APP")"
OLD_DISPLAY="$(python3 -B "$CHECK" display)"
sudo -v
CHANGED=0
SUCCESS=0
DISPLAY_ATTEMPT=0
cleanup(){
    local rc=$?
    set +e
    if [ "$CHANGED" = 1 ] && [ "$SUCCESS" = 0 ]; then
        python3 -B "$REPO/scripts/active_screen_install.py" restore "$APP" "$WORK" ||
            echo "Manual recovery required: $WORK" >&2
        systemctl --user restart "$SERVICE"
        if [ "$DISPLAY_ATTEMPT" = 1 ]; then sudo systemctl restart "$DISPLAY_SERVICE"; fi
    fi
    exit "$rc"
}
trap cleanup EXIT
python3 -B "$REPO/scripts/stage_active_company_cards.py" --root "$APP" \
    --previous "$PREVIOUS" --work "$WORK"
CHANGED=1
systemctl --user restart "$SERVICE"
NEW_PID=""
for attempt in $(seq 1 15); do
    if NEW_PID="$(python3 -B "$CHECK" pid nucbox "$APP")" && [ "$NEW_PID" != "$OLD_PID" ]; then break; fi
    NEW_PID=""
    sleep 1
done
test -n "$NEW_PID"
echo "=== VERIFY DASHBOARD API AND CARD FEED CONTRACT ==="
READY=0
for attempt in $(seq 1 6); do
    if curl -fsS --max-time 15 http://127.0.0.1:8788/api/status > "$WORK/status.json"; then
        if python3 -B - "$WORK/status.json" "$REPO/scripts" <<'PY'
import json,sys,time
sys.path.insert(0,sys.argv[2])
from active_company_cards import validate
with open(sys.argv[1]) as stream:
    row=json.load(stream)
metrics=row["company_metrics"]
assert row["operations"]["schema"]==1 and "services" in row["operations"]
assert metrics["qualification"]["correct"]==100
assert "production_cards" in metrics
raw=metrics["production_cards"]
if raw is None:
    print("Native card feed UNAVAILABLE; display remains operational and reconnects automatically")
else:
    feed=validate(raw,int(time.time()))
    if feed is None:
        raise SystemExit("Unexpected native card response")
    print("Native cards:",len(feed["cards"]))
    for card in feed["cards"]:
        print(card["id"],card["status"],card["title"])
PY
        then READY=1; break; fi
    fi
    sleep 2
done
test "$READY" = 1
for route in / /app.js /style.css; do
    file="${route#/}"
    test -n "$file" || file=index.html
    curl -fsS --max-time 8 "http://127.0.0.1:8788$route" > "$WORK/served-$file"
    cmp "$WORK/served-$file" "$WORK/stage/web/$file"
done
echo "=== RELOAD EXISTING PHYSICAL DISPLAY ==="
test "$(python3 -B "$CHECK" display)" = "$OLD_DISPLAY"
DISPLAY_ATTEMPT=1
sudo systemctl restart "$DISPLAY_SERVICE"
NEW_DISPLAY=""
for attempt in $(seq 1 15); do
    if NEW_DISPLAY="$(python3 -B "$CHECK" display)" && [ "$NEW_DISPLAY" != "$OLD_DISPLAY" ]; then break; fi
    NEW_DISPLAY=""
    sleep 1
done
test -n "$NEW_DISPLAY"
curl -fsS --max-time 8 http://127.0.0.1:8788/ >/dev/null
SUCCESS=1
echo "PRODUCTION FLOOR API, ASSETS AND PHYSICAL KIOSK PROCESS VERIFIED"
echo "Live card availability is separate; inspect the display and its connection label."
echo "API PID: $OLD_PID -> $NEW_PID; display PID: $OLD_DISPLAY -> $NEW_DISPLAY"
echo "Backups: $WORK"
