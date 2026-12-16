#!/usr/bin/env bash
set -Eeuo pipefail
REPO="$HOME/Penny/Applications/projectpenny"
CONFIG="$HOME/Penny/Config/review-server.env"
PLIST="$HOME/Library/LaunchAgents/ai.penny.review-server.plist"
ROOT_ARG="${1:?Usage: install_review_server.sh /absolute/path/to/review-package}"
if [[ ! -d "$REPO/.git" ]]; then
  mkdir -p "$(dirname "$REPO")"
  git clone --branch feature/penny-originals-foundation https://github.com/cbw29512/projectpenny.git "$REPO"
else
  git -C "$REPO" fetch origin feature/penny-originals-foundation
  git -C "$REPO" checkout feature/penny-originals-foundation
  git -C "$REPO" pull --ff-only origin feature/penny-originals-foundation
fi
mkdir -p "$(dirname "$CONFIG")" "$HOME/Library/LaunchAgents" "$HOME/Penny/Logs"
python3 - "$ROOT_ARG" "$CONFIG" <<'PY'
import os, secrets, shlex, sys
from pathlib import Path
root = Path(sys.argv[1]).expanduser().resolve(strict=True)
if not ((root / "review.json").is_file() or any((item / "review.json").is_file() for item in root.iterdir() if item.is_dir())):
    raise SystemExit("Review queue has no valid package review.json; cannot install an empty service.")
config = Path(sys.argv[2])
token = secrets.token_urlsafe(48)
config.write_text("PENNY_REVIEW_TOKEN=" + shlex.quote(token) + "\n" +
                  "PENNY_REVIEW_ROOT=" + shlex.quote(str(root)) + "\n",
                  encoding="utf-8")
os.chmod(str(config), 0o600)
print("PENNY_REVIEW_OWNER_PASSWORD=" + token)
PY
python3 - "$REPO" "$PLIST" <<'PY'
import sys
from pathlib import Path
repo, target = Path(sys.argv[1]), Path(sys.argv[2])
source = repo / "deploy/macos/ai.penny.review-server.plist"
text = source.read_text(encoding="utf-8")
home = str(Path.home())
text = text.replace("/Users/chriswilson", home)
target.write_text(text, encoding="utf-8")
PY
chmod 600 "$PLIST"
launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl kickstart -k "gui/$(id -u)/ai.penny.review-server"
