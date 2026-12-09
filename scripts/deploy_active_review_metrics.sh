#!/usr/bin/env bash
# Incremental dashboard-only update; use the already installed release backups.
set -Eeuo pipefail
umask 077
trap 'echo "Review telemetry deployment stopped at line $LINENO" >&2' ERR
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d "$HOME/penny-review-feed.XXXXXXXX")"
CHANGED=0
SUCCESS=0
DISPLAY_ATTEMPT=0
test "$(id -u)" != 0
test "$#" = 0
echo "Evidence: $WORK"
case "$(uname -s)" in
    Darwin)
        MODE=mac
        PREVIOUS="$HOME/penny-observer-usage.epxPIlQK"
        LOCK="$HOME/.penny-observer-usage-deploy.lock"
        mkdir "$LOCK"
        ;;
    Linux)
        MODE=nucbox
        PREVIOUS="$HOME/penny-screen-release.LhzGNH5E"
        APP="$HOME/.local/share/penny-command-center"
        SERVICE=penny-command-center.service
        DISPLAY_SERVICE=penny-animation-kiosk.service
        exec 9>"$HOME/.penny-command-center-deploy.lock"
        flock -n 9
        PYTHON=python3
        ;;
    *) exit 1 ;;
esac
restart_api() {
    if [ "$MODE" = mac ]; then
        sudo launchctl kickstart -k system/com.penny.animation-observer
    else
        systemctl --user restart "$SERVICE"
    fi
}
cleanup() {
    rc=$?
    set +e
    if [ "$CHANGED" = 1 ] && [ "$SUCCESS" = 0 ]; then
        "$PYTHON" -B "$REPO/scripts/active_screen_install.py" restore "$APP" "$WORK" ||
            echo "Manual file recovery required: $WORK" >&2
        restart_api || echo "Manual service recovery required" >&2
        if [ "$DISPLAY_ATTEMPT" = 1 ]; then
            sudo systemctl restart "$DISPLAY_SERVICE" || echo "Manual display recovery required" >&2
        fi
    fi
    if [ "$MODE" = mac ]; then rmdir "$LOCK"; fi
    exit "$rc"
}
trap cleanup EXIT
sudo -v
if [ "$MODE" = mac ]; then
    python3 -B - "$REPO/scripts" <<'PY' > "$WORK/identity.json"
import getpass,json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from mac_observer_identity import read_identity
python,root=read_identity(Path.home(),getpass.getuser())
print(json.dumps({"python":str(python),"root":str(root)}))
PY
    PYTHON="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["python"])' "$WORK/identity.json")"
    APP="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["root"])' "$WORK/identity.json")"
    NATIVE="$HOME/.hermes/installs/8678263d2fed4b64/environments/dfcc2aed460c447cb7bf83f457d158f0/venv/bin/python"
    LIVE="$HOME/.hermes/hermes-agent"
    echo "=== Read actual approved review scope before touching observer ==="
    env -i HOME="$HOME" HERMES_HOME="$HOME/.hermes/profiles/penny" PATH=/usr/bin:/bin:/usr/sbin:/sbin \
        "$NATIVE" -I -B "$REPO/scripts/read_product_review_metrics.py" \
        --hermes-root "$LIVE" --discover-approved > "$WORK/preflight.json"
    cat "$WORK/preflight.json"
else
    echo "=== Verify MacBook review publication and existing service identity ==="
    "$PYTHON" -B "$REPO/scripts/verify_active_review_feed.py" preflight
fi
# Both modes require an observed running original process before changing bytes.
OLD_PID="$("$PYTHON" -B "$REPO/scripts/verify_active_review_feed.py" pid "$MODE" "$APP")"
"$PYTHON" -B "$REPO/scripts/active_review_screen.py" "$MODE" --root "$APP" \
    --previous "$PREVIOUS" --work "$WORK"
CHANGED=1
restart_api
NEW_PID=""
for attempt in $(seq 1 15); do
    if NEW_PID="$("$PYTHON" -B "$REPO/scripts/verify_active_review_feed.py" pid "$MODE" "$APP")" &&
        [ "$NEW_PID" != "$OLD_PID" ]; then break; fi
    NEW_PID=""
    sleep 1
done
test -n "$NEW_PID"
if [ "$MODE" = nucbox ]; then
    "$PYTHON" -B "$REPO/scripts/verify_active_review_feed.py" api "$WORK"
    OLD_DISPLAY="$("$PYTHON" -B "$REPO/scripts/verify_active_review_feed.py" display)"
    DISPLAY_ATTEMPT=1
    sudo systemctl restart "$DISPLAY_SERVICE"
    NEW_DISPLAY=""
    for attempt in $(seq 1 15); do
        if NEW_DISPLAY="$("$PYTHON" -B "$REPO/scripts/verify_active_review_feed.py" display)" &&
            [ "$NEW_DISPLAY" != "$OLD_DISPLAY" ]; then break; fi
        NEW_DISPLAY=""
        sleep 1
    done
    test -n "$NEW_DISPLAY"
else
    sleep 6
    test "$("$PYTHON" -B "$REPO/scripts/verify_active_review_feed.py" pid mac "$APP")" = "$NEW_PID"
fi
SUCCESS=1
echo "REVIEW TELEMETRY UPDATE PASSED: $MODE ($OLD_PID -> $NEW_PID)"
echo "Backups: $WORK"
