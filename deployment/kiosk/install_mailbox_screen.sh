#!/usr/bin/env bash
# Local Maker installation only; no database writes or model execution.
set -euo pipefail
umask 077
trap 'echo "Installation stopped at line $LINENO; no inference settings changed." >&2' ERR

BASE="$HOME/.local/share/penny"
KIOSK="/opt/penny/kiosk-8bf85e3/app"
PROJECTION="$BASE/mailbox-display-4ea4c4d"
URL="https://github.com/cbw29512/projectpenny.git"
KIOSK_COMMIT="5af8203f3692e76302f2d389f531a027cbac0eca"
PROJECTION_COMMIT="4ea4c4d5f4e99d6cef1a5b51487a428be477dcbf"
SCREEN="/var/lib/penny-mailbox-display"
GROUP="penny-mailbox-screen"
DROP="/etc/systemd/system/penny-kiosk.service.d/40-mailbox-screen.conf"
USERDROP="$HOME/.config/systemd/user/penny-mailbox-poll.service.d/40-mailbox-screen.conf"
TEMP=$(mktemp -d)
POLL_PAUSED=0
PATCH_STARTED=0
BACKUP=""
cleanup() {
    local rc=$?
    trap - EXIT
    if [ "$rc" -ne 0 ]; then
        if [ "$PATCH_STARTED" -eq 1 ]; then
            echo "Restoring original kiosk after installation failure." >&2
            sudo cp "$BACKUP/kiosk.py" "$KIOSK/penny/runtime/kiosk.py" || true
            sudo cp "$BACKUP/index.html" "$KIOSK/kiosk/index.html" || true
            sudo rm -f "$KIOSK/kiosk/mailbox.mjs" "$KIOSK/kiosk/mailbox.css" "$DROP" || true
            rm -f "$USERDROP"
            sudo systemctl daemon-reload || true
            sudo systemctl restart penny-kiosk.service || true
        fi
        if [ "$POLL_PAUSED" -eq 1 ]; then
            systemctl --user daemon-reload || true
            systemctl --user start penny-mailbox-poll.timer || true
        fi
    fi
    rm -rf "$TEMP"
    exit "$rc"
}
trap cleanup EXIT

# Never replace a different release or a previously customized interface.
test "$(systemctl show penny-kiosk.service -p WorkingDirectory --value)" = "$KIOSK"
test "$(sudo git hash-object "$KIOSK/penny/runtime/kiosk.py")" = "626a639e9fbb116fa88c401c233960da34f72469"
# Preserve local screen customizations: patch only two unique HTML anchors.
sudo cat "$KIOSK/kiosk/index.html" > "$TEMP/original.html"
python3 - "$TEMP/original.html" "$TEMP/patched.html" <<'PY'
import logging
import sys
from pathlib import Path
logging.basicConfig(level=logging.INFO)
try:
    original, target = map(Path, sys.argv[1:])
    html = original.read_bytes().decode("utf-8")
    if "mailbox-messages" in html or "/mailbox.mjs" in html or "/mailbox.css" in html:
        raise ValueError("mailbox already present; review existing installation")
    head = "</head>"
    panel = '<section class="work">'
    if html.count(head) != 1 or html.count(panel) != 1:
        raise ValueError("customized HTML lacks unique insertion anchors")
    html = html.replace(head, '<link rel="stylesheet" href="/mailbox.css">\n'
                        '<script type="module" src="/mailbox.mjs"></script>\n'+head, 1)
    html = html.replace(panel, panel+'\n<div class="panel mailbox-panel">'
                        '<div class="mailbox-heading"><small>MENTOR MAIL · PRIVATE GITHUB</small>'
                        '<small id="mailbox-health">Connecting</small></div>'
                        '<p id="mailbox-updated"></p><ol id="mailbox-messages">'
                        '<li>Waiting for mailbox data</li></ol></div>', 1)
    target.write_bytes(html.encode("utf-8"))
    logging.info("Original customized HTML preserved; mailbox insertions prepared")
except Exception as exc:
    logging.error("HTML patch refused: %s", str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
    raise SystemExit(1)
PY
sudo test ! -e "$KIOSK/kiosk/mailbox.mjs"
sudo test ! -e "$KIOSK/kiosk/mailbox.css"
test ! -e "$DROP"
test ! -e "$USERDROP"
test ! -e "$PROJECTION"
test ! -e "$SCREEN"
if getent group "$GROUP" >/dev/null; then
    echo "Screen group already exists; review before installing."
    exit 1
fi
echo "Installed kiosk backend verified; customized HTML patch prepared."

# Fetch immutable commits rather than trusting a moving branch.
git init -q "$PROJECTION"
git -C "$PROJECTION" fetch --depth 1 "$URL" "$PROJECTION_COMMIT"
git -C "$PROJECTION" checkout --detach FETCH_HEAD
test "$(git -C "$PROJECTION" rev-parse HEAD)" = "$PROJECTION_COMMIT"

git init -q "$TEMP/kiosk"
git -C "$TEMP/kiosk" fetch --depth 1 "$URL" "$KIOSK_COMMIT"
git -C "$TEMP/kiosk" checkout --detach FETCH_HEAD
test "$(git -C "$TEMP/kiosk" rev-parse HEAD)" = "$KIOSK_COMMIT"

cd "$PROJECTION"
"$BASE/venv/bin/python" -B -m unittest discover -s tests -p 'test_mailbox*.py' -v
python3 -m py_compile "$TEMP/kiosk/penny/runtime/kiosk.py"
if command -v node >/dev/null; then
    node --check "$TEMP/kiosk/kiosk/mailbox.mjs"
fi

# One dedicated group permits kiosk reads, not token or operator-file access.
sudo groupadd --system "$GROUP"
sudo install -d -m 2750 -o "$(id -un)" -g "$GROUP" "$SCREEN"
# install may clear setgid on ownership change; set it explicitly.
sudo chmod 2750 "$SCREEN"

# Pause only the mailbox poller while refreshing the first projection.
POLL_PAUSED=1
systemctl --user stop penny-mailbox-poll.timer penny-mailbox-poll.service
"$BASE/venv/bin/python" -B -m penny.mailbox poll
"$BASE/venv/bin/python" -B -m penny.mailbox.display --output "$SCREEN/state.json"
test "$(stat -c %G "$SCREEN/state.json")" = "$GROUP"
# Verify actual access by the dedicated display account with its new group.
sudo -u pennykiosk -g "$GROUP" test -r "$SCREEN/state.json"

BACKUP="$HOME/penny-backups/kiosk-mailbox-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP"
sudo cat "$KIOSK/penny/runtime/kiosk.py" > "$BACKUP/kiosk.py"
sudo cat "$KIOSK/kiosk/index.html" > "$BACKUP/index.html"
cmp "$TEMP/original.html" "$BACKUP/index.html"
echo "Original kiosk files saved: $BACKUP"

# Install only the additive kiosk patch, retaining the existing office assets.
PATCH_STARTED=1
sudo install -m 0644 "$TEMP/kiosk/penny/runtime/kiosk.py" "$KIOSK/penny/runtime/kiosk.py"
sudo install -m 0644 "$TEMP/patched.html" "$KIOSK/kiosk/index.html"
for file in mailbox.mjs mailbox.css; do
    sudo install -m 0644 "$TEMP/kiosk/kiosk/$file" "$KIOSK/kiosk/$file"
done
sudo install -d -m 0755 "$(dirname "$DROP")"
printf '[Service]\nSupplementaryGroups=%s\n' "$GROUP" | sudo tee "$DROP" >/dev/null
sudo chmod 0644 "$DROP"
sudo systemctl daemon-reload
sudo systemctl restart penny-kiosk.service

# The existing five-minute timer now publishes a display snapshot after polling.
mkdir -p "$(dirname "$USERDROP")"
cat > "$USERDROP" <<'EOF'
[Service]
WorkingDirectory=%h/.local/share/penny/mailbox-display-4ea4c4d
ExecStartPost=%h/.local/share/penny/venv/bin/python -B -m penny.mailbox.display --output /var/lib/penny-mailbox-display/state.json
EOF
systemctl --user daemon-reload
systemctl --user start penny-mailbox-poll.service
systemctl --user start penny-mailbox-poll.timer

echo "=== PRIVATE KIOSK MAILBOX ==="
curl -fsS --max-time 5 http://127.0.0.1:18787/api/mailbox | python3 -c 'import json,sys; x=json.load(sys.stdin); print("Schema:",x["schema"],"| messages:",len(x["rows"]))'
echo "=== TIMERS ==="
systemctl --user list-timers --all 'penny-mailbox*' --no-pager
echo "Installation complete. Reload the kiosk browser."
