#!/usr/bin/env bash
# Owner-invoked MacBook observer-only update. No model or scheduler changes.
set -Eeuo pipefail
umask 077
trap 'echo "Observer deployment stopped at line $LINENO" >&2' ERR
test "$(uname -s)" = Darwin
test "$(id -u)" != 0
test "$#" = 0
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="system/com.penny.animation-observer"
WORK="$(mktemp -d "$HOME/penny-observer-usage.XXXXXXXX")"
LOCK="$HOME/.penny-observer-usage-deploy.lock"
mkdir "$LOCK"
echo "Evidence directory: $WORK"
CHANGED=0
SUCCESS=0
cleanup() {
    rc=$?
    set +e
    if [ "$CHANGED" = 1 ] && [ "$SUCCESS" = 0 ]; then
        echo "Restoring previous observer files" >&2
        "$PYTHON" -B "$REPO/scripts/active_screen_install.py" restore "$APP" "$WORK" ||
            echo "Manual file recovery required: $WORK" >&2
        sudo launchctl kickstart -k "$LABEL" ||
            echo "Manual observer recovery required" >&2
    fi
    rmdir "$LOCK"
    exit "$rc"
}
trap cleanup EXIT
sudo -v
# Resolve the actual existing LaunchDaemon; no guessed MacBook path.
python3 -B - "$REPO/scripts" <<'PY' > "$WORK/identity.json"
import getpass
import json
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from mac_observer_identity import read_identity
python, root = read_identity(Path.home(), getpass.getuser())
print(json.dumps({"python": str(python), "root": str(root)}))
PY
PYTHON="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["python"])' "$WORK/identity.json")"
APP="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["root"])' "$WORK/identity.json")"
observer_pid() {
    sudo launchctl print "$LABEL" > "$WORK/observer-state.private"
    "$PYTHON" -B - "$REPO/scripts" "$WORK/observer-state.private" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from mac_observer_identity import running_pid
print(running_pid(Path(sys.argv[2]).read_text()))
PY
}
OLD_PID="$(observer_pid)"
echo "=== Verify and stage exact collector ==="
"$PYTHON" -B "$REPO/scripts/stage_active_command_center.py" mac --root "$APP" \
    --output "$WORK/stage" > "$WORK/files.json"
# Run the staged reader alone. This neither imports the observer nor calls a model.
"$PYTHON" -B - "$WORK/stage/studio" <<'PY'
import json
from pathlib import Path
import sys
from time import time
sys.path.insert(0, sys.argv[1])
from company_metrics_support.read_hermes_agent_usage import read_usage
for role in ("penny", "qc"):
    row = read_usage(Path.home()/".hermes", role, now=int(time()))
    print(json.dumps({"role": role, "measurement": row}, allow_nan=False))
PY
test "$(observer_pid)" = "$OLD_PID"
"$PYTHON" -B "$REPO/scripts/active_screen_install.py" install "$APP" "$WORK"
CHANGED=1
sudo launchctl kickstart -k "$LABEL"
NEW_PID=""
for attempt in $(seq 1 15); do
    if NEW_PID="$(observer_pid)" && [ "$NEW_PID" != "$OLD_PID" ]; then break; fi
    NEW_PID=""
    sleep 1
done
test -n "$NEW_PID"
# Confirm the new observer survives its first observation/publication cycle.
sleep 6
test "$(observer_pid)" = "$NEW_PID"
SUCCESS=1
echo "OBSERVER PROCESS UPDATED: $OLD_PID -> $NEW_PID"
echo "Source and restart verified; NucBox publication readback is required."
echo "Backup: $WORK"
