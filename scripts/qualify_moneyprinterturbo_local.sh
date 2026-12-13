#!/usr/bin/env bash
# Owner-only local media smoke test. No Hermes mutation or publishing.
set -Eeuo pipefail
umask 077
trap 'echo "ERROR: MoneyPrinterTurbo pilot stopped at line $LINENO" >&2' ERR
test "$(uname -s)" = Darwin
test "$(uname -m)" = arm64
test "$(id -u)" != 0
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
REV=eebdcbc7eaa3fe9b9a1c6df1d2f7cc9a3a381375
TAG=v1.3.12
BASE="$HOME/.local/share/penny-video-engine"
SRC="$BASE/MoneyPrinterTurbo-$TAG"
mkdir -p "$BASE"
test ! -L "$BASE"
if ! command -v uv >/dev/null; then
    command -v brew >/dev/null
    brew install uv
fi
if [ ! -e "$SRC" ]; then
    git clone --depth 1 --branch "$TAG" \
        https://github.com/harry0703/MoneyPrinterTurbo.git "$SRC"
fi
test ! -L "$SRC"
test "$(git -C "$SRC" rev-parse HEAD)" = "$REV"
test -z "$(git -C "$SRC" status --porcelain --untracked-files=no)"
cd "$SRC"
uv sync --frozen --no-dev --python 3.11
WORK="$(mktemp -d "$BASE/pilot.XXXXXXXX")"
echo "Pilot directory: $WORK"
mkdir "$WORK/runtime"
cat > "$WORK/runtime/config.toml" <<'TOML'
[app]
ffmpeg_path = "/opt/homebrew/bin/ffmpeg"
subtitle_provider = ""
upload_post_auto_upload = false
upload_post_api_key = ""
enable_redis = false

[ui]
open_task_folder_on_completion = false
TOML
NARRATION="Penny Studios. Local video assembly qualification."
/usr/bin/say -o "$WORK/narration.aiff" "$NARRATION"
ffmpeg -v error -i "$WORK/narration.aiff" "$WORK/narration.wav"
ffmpeg -v error -f lavfi -i "color=c=navy:s=1080x1920:r=30" \
    -t 6 -c:v libx264 -pix_fmt yuv420p "$WORK/source.mp4"
# Supplied local script, media and narration avoid external generation.
# No inherited provider credentials; no web server, scheduler or auto-post.
env -i HOME="$HOME" PATH="$PATH" TMPDIR="${TMPDIR:-/tmp}" \
    MPT_HOME="$WORK/runtime" IMAGEIO_FFMPEG_EXE="/opt/homebrew/bin/ffmpeg" \
    "$SRC/.venv/bin/python" "$SRC/cli.py" \
    --video-subject "Local assembly qualification" \
    --video-script "$NARRATION" \
    --video-source local --video-materials "$WORK/source.mp4" \
    --custom-audio-file "$WORK/narration.wav" \
    --video-aspect 9:16 --video-count 1 --bgm-type none \
    --no-subtitle-enabled --stop-at video > "$WORK/result.json"
"$SRC/.venv/bin/python" - "$WORK" <<'PY'
import json
import logging
from pathlib import Path
import shutil
import sys

try:
    root = Path(sys.argv[1]).resolve(strict=True)
    result = json.loads((root / "result.json").read_text())
    videos = result["result"]["videos"]
    if type(videos) is not list or len(videos) != 1:
        raise ValueError("Expected exactly one output video")
    path = Path(videos[0]).resolve(strict=True)
    if not path.is_relative_to(root / "runtime" / "storage") or not path.is_file():
        raise ValueError("Unexpected output path")
    if path.stat().st_size == 0:
        raise ValueError("Empty output")
    shutil.copyfile(path, root / "preview.mp4")
except Exception:
    logging.exception("Local render output refused")
    raise
PY
ffprobe -v error -show_entries stream=codec_name,codec_type,width,height \
    -show_entries format=duration,size -of json "$WORK/preview.mp4"
ffmpeg -v error -xerror -i "$WORK/preview.mp4" -f null -
echo "PASS: Local MoneyPrinterTurbo assembly and full decode"
echo "Preview: $WORK/preview.mp4"
echo "Not an accepted commercial product; no publication authorized."
