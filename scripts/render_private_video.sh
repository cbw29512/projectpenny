#!/usr/bin/env bash
# Owner-side private preview only. No installation, model calls or upload.
set -Eeuo pipefail
umask 077
trap 'echo "ERROR: Private video preview stopped at line $LINENO" >&2' ERR
test "$(uname -s)" = Darwin
test "$#" -ge 3
# Default preserves the previously qualified portrait preview behavior.
ASPECT=9:16
PREPARED=""
CLIP_SECONDS=60
IMAGE_MOTION=static
FIT_MODE=cover
if [ "$1" = "--prepared" ]; then
    test "$#" -ge 6
    PREPARED="$2"
    ASPECT="$3"
    shift 3
    case "$ASPECT" in 9:16|16:9) ;; *) exit 1;; esac
    case "$PREPARED" in /*) ;; *) exit 1;; esac
fi
test "$#" -ge 3
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
HERE="$(cd "$(dirname "$0")" && pwd)"
SCRIPT="$1"
OUT="$2"
shift 2
SRC="$HOME/.local/share/penny-video-engine/MoneyPrinterTurbo-v1.3.12"
PY="$SRC/.venv/bin/python"
test "$(git -C "$SRC" rev-parse HEAD)" = eebdcbc7eaa3fe9b9a1c6df1d2f7cc9a3a381375
test -z "$(git -C "$SRC" status --porcelain --untracked-files=no)"
test -x "$PY"
# Absolute regular local files only; comma is MPT's path separator.
MATERIALS=""
for FILE in "$@"; do
    case "$FILE" in /*) ;; *) echo "Absolute material path required" >&2; exit 1;; esac
    case "$FILE" in *,*) echo "Comma in material path" >&2; exit 1;; esac
    test -f "$FILE" && test ! -L "$FILE"
    MATERIALS="${MATERIALS:+$MATERIALS,}$FILE"
done
case "$OUT" in /*) ;; *) echo "Absolute output path required" >&2; exit 1;; esac
if [ -n "$PREPARED" ]; then
    # Validate the exact prepared source before allocating a render workspace.
    PLAN="$("$PY" "$HERE/prepared_video_contract.py" "$SCRIPT" "$PREPARED" "$@")"
    CLIP_SECONDS="$("$PY" -c 'import json,sys; print(json.loads(sys.argv[1])["clip_seconds"])' "$PLAN")"
    IMAGE_MOTION=zoom
    FIT_MODE=contain
fi
mkdir -m 700 "$OUT"
if [ -n "$PREPARED" ]; then
    printf '%s\n' "$PLAN" > "$OUT/assembly-plan.json"
    # Preserve supplied narration and captions; do not synthesize a second voice.
    test -f "$PREPARED/narration.wav" && test ! -L "$PREPARED/narration.wav"
    test -f "$PREPARED/captions.srt" && test ! -L "$PREPARED/captions.srt"
    mkdir "$OUT/speech"
    cp "$PREPARED/narration.wav" "$OUT/speech/narration.wav"
    cp "$PREPARED/captions.srt" "$OUT/speech/captions.srt"
    # Use the existing caption parser to reject malformed or empty timing.
    "$PY" - "$HERE" "$OUT/speech/captions.srt" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from inspect_private_video import cues
cues(Path(sys.argv[2]).read_bytes(), max_cues=1000)
PY
else
    "$PY" "$HERE/local_narration_captions.py" "$SCRIPT" "$OUT/speech"
fi
NARRATION="$("$PY" -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1]))))' "$SCRIPT")"
mkdir "$OUT/runtime"
cat > "$OUT/runtime/config.toml" <<'TOML'
[app]
ffmpeg_path = "/opt/homebrew/bin/ffmpeg"
subtitle_provider = ""
upload_post_auto_upload = false
upload_post_api_key = ""
enable_redis = false
[ui]
open_task_folder_on_completion = false
TOML
(
    cd "$SRC"
    env -i HOME="$HOME" PATH="$PATH" TMPDIR="${TMPDIR:-/tmp}" \
        MPT_HOME="$OUT/runtime" IMAGEIO_FFMPEG_EXE="/opt/homebrew/bin/ffmpeg" \
        "$PY" "$SRC/cli.py" --video-subject "Original private pilot" \
        --video-script "$NARRATION" --video-source local \
        --video-materials "$MATERIALS" --custom-audio-file "$OUT/speech/narration.wav" \
        --video-count 1 --video-aspect "$ASPECT" --video-concat-mode sequential \
        --video-clip-duration "$CLIP_SECONDS" --n-threads 2 --image-motion "$IMAGE_MOTION" \
        --video-fit-mode "$FIT_MODE" \
        --bgm-type none --no-subtitle-enabled --stop-at video > "$OUT/result.json"
)
VIDEO="$("$PY" - "$OUT" <<'PY'
import json, logging, sys
from pathlib import Path
try:
    root = Path(sys.argv[1]).resolve(strict=True)
    rows = json.loads((root / "result.json").read_text())["result"]["videos"]
    if type(rows) is not list or len(rows) != 1:
        raise ValueError("Expected one video")
    path = Path(rows[0]).resolve(strict=True)
    if not path.is_relative_to(root / "runtime/storage") or not path.is_file():
        raise ValueError("Unexpected render path")
    if not path.stat().st_size:
        raise ValueError("Empty render")
    print(path)
except Exception:
    logging.exception("Preview output refused")
    raise
PY
)"
# Add selectable embedded captions and retain the uploadable SRT.
ffmpeg -nostdin -v error -n -i "$VIDEO" -i "$OUT/speech/captions.srt" \
    -map 0:v:0 -map 0:a:0 -map 1:s:0 -c:v copy -c:a copy -c:s mov_text \
    -metadata:s:s:0 language=eng -movflags +faststart "$OUT/preview.mp4"
if [ -n "$PREPARED" ]; then
    "$PY" "$HERE/inspect_private_video.py" "$OUT/preview.mp4" \
        "$OUT/speech/captions.srt" --aspect "$ASPECT" \
        --binary-dir /opt/homebrew/bin --narration "$OUT/speech/narration.wav" \
        > "$OUT/inspection.json"
    cat "$OUT/inspection.json"
else
    ffmpeg -nostdin -v error -xerror -i "$OUT/preview.mp4" -f null -
    ffprobe -v error -show_entries stream=codec_type,codec_name,width,height \
        -show_entries format=duration,size -of json "$OUT/preview.mp4"
fi
echo "Private preview: $OUT/preview.mp4"
echo "Captions: $OUT/speech/captions.srt"
echo "Owner preview only; no native acceptance or publication."
