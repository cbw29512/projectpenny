#!/usr/bin/env bash
set -Eeuo pipefail
SOURCE="$(cd "$(dirname "$0")" && pwd)/penny-review-tunnel.service"
DEST="$HOME/.config/systemd/user/penny-review-tunnel.service"
if [[ ! -f "$SOURCE" ]]; then
  echo "Missing service unit: $SOURCE" >&2
  exit 1
fi
mkdir -p "$(dirname "$DEST")"
install -m 600 "$SOURCE" "$DEST"
systemctl --user daemon-reload
systemctl --user enable --now penny-review-tunnel.service
systemctl --user --no-pager --full status penny-review-tunnel.service
