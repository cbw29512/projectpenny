#!/usr/bin/env bash
# Install a held browser runtime from an exact tracked revision.
# No SSH activation, sudoers installation, task release or browser execution.
set -Eeuo pipefail
umask 077
[[ $# = 1 && $1 =~ ^[0-9a-f]{40}$ ]]
REV="$1"
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
ACCOUNT=penny-browser-link
TARGET=/opt/penny-browser-link
STATE=/var/lib/penny-browser-link
HOME_DIR=/home/penny-browser-link
[[ "$(uname -s)" = Linux && "$(id -u)" != 0 ]]
[[ "$(git -C "$ROOT" rev-parse HEAD)" = "$REV" ]]
[[ -z "$(git -C "$ROOT" status --porcelain --untracked-files=no)" ]]
WORK="$(mktemp -d)"
CREATED=()
USER_CREATED=0
PASSED=0
cleanup() {
    local rc=$?
    set +e
    if [[ "$PASSED" = 0 ]]; then
        for path in "${CREATED[@]}"; do sudo rm -rf -- "$path" || echo "Rollback failed: $path" >&2; done
        if [[ "$USER_CREATED" = 1 ]]; then sudo userdel "$ACCOUNT" || echo "Identity rollback failed" >&2; fi
    fi
    rm -rf -- "$WORK"
    exit "$rc"
}
trap cleanup EXIT
trap 'echo "ERROR: Browser install stopped at line $LINENO" >&2' ERR
sudo -v
for command in /usr/bin/systemd-run /usr/bin/python3 /usr/sbin/visudo /usr/sbin/sshd /snap/bin/chromium; do
    test -x "$command"
done
# Use the protected system executable, not a user-managed Hermes/NVM PATH entry.
NODE="$(realpath -e /usr/bin/node)"
test -x "$NODE"
# Refuse to modify pre-existing identities or paths.
! getent passwd "$ACCOUNT" >/dev/null
! getent group "$ACCOUNT" >/dev/null
for path in "$TARGET" "$STATE" "$HOME_DIR" /etc/sudoers.d/penny-browser-link /etc/ssh/sshd_config.d/92-penny-browser-link.conf /etc/ssh/penny-browser-link.authorized_keys; do
    if sudo test -e "$path" || sudo test -L "$path"; then
        echo "Existing browser object; reconcile first: $path" >&2
        exit 1
    fi
done
# Archive tracked source only; reject links and special objects.
git -C "$ROOT" archive "$REV" penny deployment/browser scripts/run_profit_browser_trial.py scripts/browser_qc_run.mjs scripts/browser_qc_dom.mjs scripts/browser_qc_layout.mjs scripts/browser_qc_pipe.mjs | tar -x -C "$WORK"
test -z "$(find "$WORK" ! -type f ! -type d -print)"
for name in run-browser isolated-browser isolated-browser-root; do
    /bin/sh -n "$WORK/deployment/browser/$name"
done
sudo /usr/sbin/visudo -cf "$WORK/deployment/browser/penny-browser-link.sudoers"
sudo /usr/sbin/sshd -t
/usr/bin/python3 -I -B - "$WORK" "$REV" "$NODE" <<'PY'
import json
import os
from pathlib import Path
import sys
root, revision, node = sys.argv[1:]
p = Path(node)
for item in (p, *p.parents):
    s = item.stat()
    if s.st_uid != 0 or s.st_mode & 0o022:
        raise SystemExit("Unprotected Node path")
Path(root, "browser.json").write_text(json.dumps({
    "host_netns": os.readlink("/proc/self/ns/net"), "node": node
}))
Path(root, "revision").write_text(revision + "\n")
PY
sudo useradd --system --user-group --no-create-home --home-dir "$HOME_DIR" --shell /bin/sh "$ACCOUNT"
USER_CREATED=1
sudo install -d -o root -g root -m 0755 "$TARGET"
CREATED+=("$TARGET")
sudo cp -R -- "$WORK/penny" "$WORK/scripts" "$TARGET/"
sudo chown -R root:root "$TARGET"
sudo chmod -R a+rX,go-w "$TARGET"
for name in run-browser isolated-browser isolated-browser-root; do
    sudo install -o root -g root -m 0755 "$WORK/deployment/browser/$name" "$TARGET/$name"
done
for name in browser.json revision; do
    sudo install -o root -g root -m 0644 "$WORK/$name" "$TARGET/$name"
done
# Store candidate access configuration privately; do not activate it.
sudo install -d -o root -g root -m 0700 "$TARGET/held"
for name in penny-browser-link.conf penny-browser-link.sudoers; do
    sudo install -o root -g root -m 0400 "$WORK/deployment/browser/$name" "$TARGET/held/$name"
done
sudo install -d -o "$ACCOUNT" -g "$ACCOUNT" -m 0700 "$STATE"
CREATED+=("$STATE")
sudo install -d -o "$ACCOUNT" -g "$ACCOUNT" -m 0700 "$HOME_DIR"
CREATED+=("$HOME_DIR")
sudo install -d -o "$ACCOUNT" -g "$ACCOUNT" -m 0700 "$HOME_DIR/snap" "$HOME_DIR/snap/chromium" "$HOME_DIR/snap/chromium/common"
# Verify installed imports as the unprivileged identity without execution.
sudo -u "$ACCOUNT" /usr/bin/python3 -I -B -c 'import sys; sys.path.insert(0,"/opt/penny-browser-link"); from penny.qc.browser_entrypoint import main; from scripts.run_profit_browser_trial import trial'
PASSED=1
echo "HELD BROWSER RUNTIME INSTALLED: $REV"
echo "No SSH or sudoers access activated; no product executed or task released."
