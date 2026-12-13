#!/usr/bin/env bash
# Owner-host private production chain. Existing Hermes remains sole dispatcher.
set -Eeuo pipefail
umask 077
trap 'echo "Production stopped at line $LINENO; preserve all checkpoints" >&2' ERR

if [[ $# -ne 15 ]]; then
    echo "Usage: $0 VOICE_PY VOICE_MODEL REFERENCE TRANSCRIPT MPT_PY MPT WHISPER MFLUX_PY MLX_MODEL ORIGINALS REVIEWS FIRST SECOND OPENING_BATCH OUTPUT" >&2
    exit 2
fi
VOICE_PY="$1"; VOICE_MODEL="$2"; REFERENCE="$3"; TRANSCRIPT="$4"; MPT_PY="$5"
MPT="$6"; WHISPER="$7"; MLX_PY="$8"; MLX="$9"; ART="${10}"; REVIEWS="${11}"
FIRST="${12}"; SECOND="${13}"; OPENING_BATCH="${14}"; OUT="${15}"
cd "$(dirname "$0")/.."
STORY="examples/faceless/truth_day.json"
OPEN="examples/faceless/truth_day_opening_shots.json"
DIRECTION="examples/faceless/truth_day_episode_direction.json"
DIGEST="f59c825126ddacf12ae0401b494080c9905982f22715cc887a40dbfb2c87ac70"
mkdir -p "$OUT"

gate() {
    "$MLX_PY" - "$1" "$2" <<'PYTHON'
import json
import sys
from pathlib import Path
try:
    row=json.loads(Path(sys.argv[1]).read_text())
    if row.get(sys.argv[2]) is not True or row.get("deferred") is True:
        print("Incomplete or deferred production stage: "+sys.argv[1],file=sys.stderr)
        raise SystemExit(75)
    if row.get("native_accepted") is not False or row.get("publication_authorized") is not False:
        raise ValueError("Unexpected private-stage authority")
except Exception as exc:
    print(str(exc),file=sys.stderr)
    raise
PYTHON
}

echo "=== RETAINED OPENING ==="
"$MLX_PY" -m scripts.run_mlx_opening "$OPEN" "$ART" "$REVIEWS" "$MLX" "$OPENING_BATCH" \
    --retained-shot 02-phone --retained-first "$FIRST" --retained-second "$SECOND" --apply
gate "$OPENING_BATCH/report.json" all_candidates_selected

echo "=== EPISODE NARRATION ==="
QUALIFICATION="$HOME/.local/share/penny-voice-engine/storyteller-qualification-20261211-103647/output"
if [[ ! -f "$QUALIFICATION/report.json" ]]; then
    echo "Existing Storyteller trial evidence missing: $QUALIFICATION" >&2
    exit 1
fi
# A complete narration still gets all of its original identity checks, but
# do not unload/reload Penny merely to verify an already finished batch.
if [[ -f "$OUT/narration/report.json" && ! -e "$OUT/narration/penny-restore-required.json" && ! -L "$OUT/narration/penny-restore-required.json" ]] \
    && gate "$OUT/narration/report.json" complete; then
    "$VOICE_PY" -m scripts.run_episode_narration "$STORY" "$REFERENCE" "$TRANSCRIPT" \
        "$VOICE_MODEL" "$OUT/narration" "$DIGEST" --qualification "$QUALIFICATION"
else
    "$VOICE_PY" -m scripts.run_episode_narration "$STORY" "$REFERENCE" "$TRANSCRIPT" \
        "$VOICE_MODEL" "$OUT/narration" "$DIGEST" --qualification "$QUALIFICATION" --sequential --apply
fi
gate "$OUT/narration/report.json" complete

echo "=== EPISODE CAPTIONS ==="
"$MPT_PY" -m scripts.run_episode_captions "$STORY" "$OUT/narration" "$MPT" "$WHISPER" \
    "$OUT/captions" --apply
gate "$OUT/captions/report.json" complete

echo "=== EPISODE SCENES ==="
"$MLX_PY" -m scripts.run_episode_scenes "$STORY" "$DIRECTION" "$OPEN" "$ART" "$REVIEWS" \
    "$OPENING_BATCH" "$FIRST" "$SECOND" "$OUT/narration" "$OUT/captions" "$WHISPER" \
    "$MLX" sd_xl_base_1.0.safetensors "$MPT" "$MPT_PY" "$OUT/scenes" --apply
gate "$OUT/scenes/report.json" complete

echo "=== EPISODE ASSEMBLY ==="
if [[ ! -d "$OUT/final" ]]; then
    "$MPT_PY" -m scripts.assemble_private_episode "$STORY" "$OUT/narration" "$OUT/captions" \
        "$WHISPER" "$OUT/scenes/report.json" "$OUT/final" --apply
fi
gate "$OUT/final/report.json" complete

echo "=== RENDERED FRAME QC ==="
"$MLX_PY" -m scripts.review_private_episode "$OUT/final" "$OUT/scenes/report.json" \
    "$DIGEST" "$OUT/review" --apply
gate "$OUT/review/report.json" all_samples_pass
echo "Private episode and sampled QC available at $OUT; no native or publication authority."
