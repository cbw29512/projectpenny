#!/usr/bin/env bash
# One editorial proof of concept, not a production worker.
set -Eeuo pipefail
umask 077
trap 'echo "ERROR: Editorial pilot stopped at line $LINENO" >&2' ERR
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="$HOME/.local/share/penny-video-engine"
PY="$BASE/MoneyPrinterTurbo-v1.3.12/.venv/bin/python"
WORK="$(mktemp -d "$BASE/editorial.XXXXXXXX")"
"$PY" "$HERE/penny_editorial_pilot.py" "$WORK/assets"
bash "$HERE/render_private_video.sh" "$WORK/assets/script.json" "$WORK/render" "$WORK/assets/editorial.png"
echo "Owner review required: listen, inspect captions and decide whether this format is worth testing."
