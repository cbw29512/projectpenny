#!/usr/bin/env bash
# Presentation-only release: leave API process, models and MacBook untouched.
set -Eeuo pipefail
umask 077
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
APP="$HOME/.local/share/penny-command-center"
PREVIOUS="$HOME/penny-flex-floor.jad3l2uV"
WORK="$(mktemp -d "$HOME/penny-screen-consolidation.XXXXXXXX")"
CHECK="$REPO/scripts/verify_active_review_feed.py"
exec 9>"$HOME/.penny-command-center-deploy.lock"
flock -n 9
OLD_API="$(python3 -B "$CHECK" pid nucbox "$APP")"
OLD_DISPLAY="$(python3 -B "$CHECK" display)"
sudo -v
CHANGED=0
SUCCESS=0
ATTEMPT=0
cleanup(){
    local rc=$?
    set +e
    if [ "$CHANGED" = 1 ] && [ "$SUCCESS" = 0 ]; then
        python3 -B "$REPO/scripts/active_screen_install.py" restore "$APP" "$WORK" ||
            echo "Manual recovery required: $WORK" >&2
        if [ "$ATTEMPT" = 1 ]; then sudo systemctl restart penny-animation-kiosk.service; fi
    fi
    exit "$rc"
}
trap cleanup EXIT
python3 -B "$REPO/scripts/consolidate_active_company_screen.py" --root "$APP" \
    --previous "$PREVIOUS" --work "$WORK"
CHANGED=1
for route in / /app.js /style.css; do
    file="${route#/}"
    test -n "$file" || file=index.html
    curl -fsS --max-time 8 "http://127.0.0.1:8788$route" > "$WORK/served-$file"
    cmp "$WORK/served-$file" "$WORK/stage/web/$file"
done
curl -fsS --max-time 8 http://127.0.0.1:8788/api/status > "$WORK/status.json"
python3 - "$WORK/status.json" <<'PY'
import json,sys
with open(sys.argv[1]) as stream:
    data=json.load(stream)
assert data["operations"]["schema"]==1 and "services" in data["operations"]
assert "production_cards" in data["company_metrics"]
feed=data["company_metrics"]["production_cards"]
print("Native task feed:",len(feed["cards"]) if feed else "unavailable")
PY
test "$(python3 -B "$CHECK" pid nucbox "$APP")" = "$OLD_API"
test "$(python3 -B "$CHECK" display)" = "$OLD_DISPLAY"
ATTEMPT=1
sudo systemctl restart penny-animation-kiosk.service
NEW_DISPLAY=""
for attempt in $(seq 1 15); do
    if NEW_DISPLAY="$(python3 -B "$CHECK" display)" && [ "$NEW_DISPLAY" != "$OLD_DISPLAY" ]; then break; fi
    NEW_DISPLAY=""
    sleep 1
done
test -n "$NEW_DISPLAY"
curl -fsS --max-time 8 http://127.0.0.1:8788/ >/dev/null
SUCCESS=1
echo "CONSOLIDATED SCREEN VERIFIED — API unchanged, display reloaded"
echo "Backups: $WORK"
