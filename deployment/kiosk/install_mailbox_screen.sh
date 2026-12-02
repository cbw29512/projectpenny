#!/usr/bin/env bash
# Local Maker installation only; no database writes or model execution.
set -euo pipefail
umask 077
trap 'echo "Installation stopped at line $LINENO; no inference settings changed." >&2' ERR

BASE="$HOME/.local/share/penny"
KIOSK="/opt/penny/kiosk-314a23b/app"
PROJECTION="$BASE/mailbox-display-4ea4c4d"
URL="https://github.com/cbw29512/projectpenny.git"
KIOSK_COMMIT="1f7d89309d6b160b3edbf707cefe9afabcbec759"
PROJECTION_COMMIT="4ea4c4d5f4e99d6cef1a5b51487a428be477dcbf"
SCREEN="/var/lib/penny-mailbox-display"
GROUP="penny-mailbox-screen"
DROP="/etc/systemd/system/penny-kiosk.service.d/40-mailbox-screen.conf"
USERDROP="$HOME/.config/systemd/user/penny-mailbox-poll.service.d/40-mailbox-screen.conf"
TEMP=$(mktemp -d)
trap 'rm -rf "$TEMP"' EXIT

# Never replace a different release or a previously customized interface.
test "$(systemctl show penny-kiosk.service -p WorkingDirectory --value)" = "$KIOSK"
test "$(git hash-object "$KIOSK/penny/runtime/kiosk.py")" = "850da19dfc46895dc903f8484b3ecd60ba68265f"
test "$(git hash-object "$KIOSK/kiosk/index.html")" = "3f6480fac268e583fb34192349d2d0aea60f0a03"
test ! -e "$KIOSK/kiosk/mailbox.mjs"
test ! -e "$KIOSK/kiosk/mailbox.css"
test ! -e "$DROP"
test ! -e "$USERDROP"
test ! -e "$PROJECTION"
test ! -e "$SCREEN"
if getent group "$GROUP" >/dev/null; then
    echo "Screen group already exists; review before installing."
    exit 1
fi
echo "Installed kiosk revision verified."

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

# Pause only the mailbox poller while refreshing the first projection.
systemctl --user stop penny-mailbox-poll.timer penny-mailbox-poll.service
"$BASE/venv/bin/python" -B -m penny.mailbox poll
"$BASE/venv/bin/python" -B -m penny.mailbox.display --output "$SCREEN/state.json"
test "$(stat -c %G "$SCREEN/state.json")" = "$GROUP"

BACKUP="$HOME/penny-backups/kiosk-mailbox-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP"
cp "$KIOSK/penny/runtime/kiosk.py" "$BACKUP/kiosk.py"
cp "$KIOSK/kiosk/index.html" "$BACKUP/index.html"
echo "Original kiosk files saved: $BACKUP"

# Install only the additive kiosk patch, retaining the existing office assets.
sudo install -m 0644 "$TEMP/kiosk/penny/runtime/kiosk.py" "$KIOSK/penny/runtime/kiosk.py"
for file in index.html mailbox.mjs mailbox.css; do
    sudo install -m 0644 "$TEMP/kiosk/kiosk/$file" "$KIOSK/kiosk/$file"
done
sudo install -d -m 0755 "$(dirname "$DROP")"
printf '[Service]\nSupplementaryGroups=%s\n' "$GROUP" | sudo tee "$DROP" >/dev/null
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
