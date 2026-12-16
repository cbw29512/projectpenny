#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
REPO="$HOME/Penny/Applications/projectpenny"
CONFIG="$HOME/Penny/Config/review-server.env"
PLIST="$HOME/Library/LaunchAgents/ai.penny.review-server.plist"
DISPATCH_PLIST="$HOME/Library/LaunchAgents/ai.penny.regeneration-dispatcher.plist"
ROOT_ARG="${1:?Usage: install_review_server.sh /absolute/path/to/review-queue}"
if [[ ! -d "$REPO/.git" ]]; then
  mkdir -p "$(dirname "$REPO")"
  git clone --branch feature/penny-originals-foundation https://github.com/cbw29512/projectpenny.git "$REPO"
else
  git -C "$REPO" fetch origin feature/penny-originals-foundation
  git -C "$REPO" checkout feature/penny-originals-foundation
  git -C "$REPO" pull --ff-only origin feature/penny-originals-foundation
fi
mkdir -p "$ROOT_ARG" "$(dirname "$CONFIG")" "$HOME/Library/LaunchAgents" "$HOME/Penny/Logs" "$HOME/Penny/Locks"
python3 - "$ROOT_ARG" "$CONFIG" <<'PY'
import os, secrets, shlex, sys, tempfile
from pathlib import Path
root = Path(sys.argv[1]).expanduser().resolve(strict=True)
if not root.is_dir():
    raise SystemExit("Review queue root must be a directory.")
config = Path(sys.argv[2])
token = secrets.token_urlsafe(48)
if config.is_symlink():
    raise SystemExit("Refusing symlink review config")
temp = None
try:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=config.parent,
                                     prefix=".review-config-", delete=False) as stream:
        temp = Path(stream.name)
        stream.write("PENNY_REVIEW_TOKEN=" + shlex.quote(token) + "\n" +
                     "PENNY_REVIEW_ROOT=" + shlex.quote(str(root)) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, config)
finally:
    if temp is not None:
        temp.unlink(missing_ok=True)
print("PENNY_REVIEW_OWNER_PASSWORD=" + token)
PY
python3 - "$REPO" "$PLIST" "$DISPATCH_PLIST" <<'PY'
import sys
from pathlib import Path
repo = Path(sys.argv[1])
for source_name, target_name in (
    ("ai.penny.review-server.plist", sys.argv[2]),
    ("ai.penny.regeneration-dispatcher.plist", sys.argv[3]),
):
    source = repo / "deploy/macos" / source_name
    text = source.read_text(encoding="utf-8")
    text = text.replace("/Users/chriswilson", str(Path.home()))
    target = Path(target_name)
    target.write_text(text, encoding="utf-8")
PY
chmod 600 "$PLIST" "$DISPATCH_PLIST"
for label in ai.penny.review-server ai.penny.regeneration-dispatcher; do
  target="$HOME/Library/LaunchAgents/$label.plist"
  launchctl bootout "gui/$(id -u)" "$target" >/dev/null 2>&1 || true
  launchctl bootstrap "gui/$(id -u)" "$target"
  launchctl kickstart -k "gui/$(id -u)/$label"
done
