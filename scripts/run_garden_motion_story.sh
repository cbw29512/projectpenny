#!/bin/bash
# Owner-invoked three-shot garden story. Reuse all qualified environments.
set -Eeuo pipefail
umask 077
export PATH="/opt/homebrew/bin:$PATH"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
trap 'echo "Garden story stopped at line $LINENO; retain checkpoints." >&2' ERR
cd "$(dirname "$0")/.."

D="$HOME/Penny/Deliverables"
PILOT="$D/print-production/garden-robots-pilot"
FLUX="$HOME/.local/share/penny-mflux-0.24.0/bin/python"
LTX="$HOME/Penny/Environments/ltx-video/.venv/bin/python"
VOICE="$HOME/.local/share/penny-voice-engine/mlx-audio-0.6.10/bin/python"
REF="$HOME/.local/share/penny-voice-engine/original-voice-20261211-102233/output"
CACHE="$HOME/.cache/huggingface/hub"
IMAGE_MODEL="$CACHE/models--mflux-community--flux-2-klein-base-4b-mflux-q8/snapshots/eba2ef41e5ac332b91f845f297086b23925e683d"
WATER="$PILOT/reference-trials/anchor-only-20261215T151200Z"
ART="$PILOT/continuity-story-01"
STORY="$D/garden-motion-story-01"
MIDDLE="$D/garden-narrated-motion-01"

for PY in "$FLUX" "$LTX" "$VOICE"; do test -x "$PY"; done
test -d "$IMAGE_MODEL"
test -f "$MIDDLE/final/result.json"
test -f "$REF/storyteller.wav"
test -f "$REF/script.txt"
MODEL="$(
    for DIR in "$HOME/.cache/huggingface" "$HOME/.local/share/penny-models" "$HOME/.local/share/penny-voice-engine"; do
        if [ -d "$DIR" ]; then
            find "$DIR" -type d -name 37e955a1deb861c088ae5f3a67043185f3d1a60c
        fi
    done | sort -u
)"
test -d "$MODEL"

if [ -e "$STORY" ]; then
    echo "Story workspace already exists. Inspect its evidence; do not rerender."
    ls -lah "$STORY"
    exit 1
fi

# Verify middle scene before spending time on the new artwork.
"$VOICE" -B -c 'from pathlib import Path; import sys; from scripts.export_motion_previews import verified_narrated; print(verified_narrated(Path(sys.argv[1]))[0])' "$MIDDLE"

echo "=== COMPLETE GARDEN CHARACTER ARTWORK ==="
"$FLUX" -B -m scripts.run_garden_continuity \
    "$PILOT/plan/jobs" "$PILOT/production/artwork-1" "$WATER" "$IMAGE_MODEL" "$ART" --execute

for ASSET in plant-line bloom-line; do
    echo "=== MOTION: $ASSET ==="
    MOTION="$D/ltx-garden-motion-$ASSET"
    SCENE="$D/garden-narrated-motion-$ASSET"
    # The motion module verifies exact identity and reuses matching completed clips.
    RECORD=$("$LTX" -B -m scripts.trial_ltx_motion "$ART/$ASSET" "$CACHE" "$MOTION")
    MOTION=$("$LTX" -B -c 'import json,sys; r=json.loads(sys.argv[1]); print(r.get("directory",sys.argv[2]))' "$RECORD" "$MOTION")
    if [ -f "$SCENE/final/result.json" ]; then
        "$VOICE" -B -c 'from pathlib import Path; import sys; from scripts.export_motion_previews import verified_narrated,verified; import json; p=Path(sys.argv[1]); verified_narrated(p); _,r,_=verified(Path(sys.argv[2])); assert json.loads((p/"final/plan.json").read_text())["video_sha256"]==r["video_sha256"]' "$SCENE" "$MOTION"
        continue
    fi
    if [ -L "$SCENE" ] || [ -e "$SCENE/final" ]; then
        echo "Unsafe or incomplete assembly retained: $SCENE"
        exit 1
    fi
    mkdir -p -m 700 "$SCENE"
    if [ -f "$SCENE/voice/result.json" ]; then
        echo "=== REUSE VERIFIED STORYTELLER: $ASSET ==="
        "$VOICE" -B -m scripts.reuse_short_storyteller "$SCENE/voice" "$MOTION" "$ASSET"
    elif [ -e "$SCENE/voice" ]; then
        echo "Partial voice take retained: $SCENE/voice"
        exit 1
    else
        echo "=== STORYTELLER: $ASSET ==="
        "$VOICE" -B -m scripts.prepare_short_storyteller \
            "$MOTION" "$MODEL" "$REF/storyteller.wav" "$REF/script.txt" "$SCENE/voice" --asset "$ASSET"
    fi
    SPEECH="$SCENE/voice/speech"
    "$VOICE" -B -m scripts.assemble_motion_narration \
        "$MOTION" "$SPEECH/script.json" "$SPEECH" "$SCENE/final" > "$SCENE/assembly-plan.json"
    SHA=$("$VOICE" -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["plan_sha256"])' "$SCENE/assembly-plan.json")
    "$VOICE" -B -m scripts.assemble_motion_narration \
        "$MOTION" "$SPEECH/script.json" "$SPEECH" "$SCENE/final" --apply-plan-sha256 "$SHA"
done

echo "=== JOIN THREE DISTINCT SCENES ==="
SCENES=("$D/garden-narrated-motion-plant-line" "$MIDDLE" "$D/garden-narrated-motion-bloom-line")
PLAN=$("$VOICE" -B -m scripts.assemble_motion_story "$STORY" "${SCENES[@]}")
SHA=$("$VOICE" -B -c 'import json,sys; print(json.loads(sys.argv[1])["plan_sha256"])' "$PLAN")
"$VOICE" -B -m scripts.assemble_motion_story "$STORY" "${SCENES[@]}" --apply-plan-sha256 "$SHA"
ls -lh "$STORY/preview.mp4"
