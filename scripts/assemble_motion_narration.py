"""Assemble a genuine LTX motion preview with existing prepared speech.

No still-image substitution, loop, time stretching, inference or publishing.
"""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess

from penny.qc.macbook_admission import worker_slot
from scripts.export_motion_previews import verified
from scripts.inspect_private_video import inspect
from scripts.prepared_video_contract import speech_preflight
from scripts.run_owner_short_video import identify, copy_exact, fingerprint
from scripts.trial_print_reference import write

logger = logging.getLogger(__name__)


def timing(result, speech):
    try:
        frames, fps = result["frames"], result["fps"]
        if type(frames) is not int or type(fps) is not int or not 1 <= frames <= 2400 or not 1 <= fps <= 60:
            raise ValueError("Invalid source frame inventory")
        duration = Fraction(frames, fps)
        seconds = speech["audio_seconds"]
        if not 0 <= float(duration)-seconds <= 0.25:
            raise ValueError("Narration must fit the motion clip within 250ms; prepare a matching line")
        return {"frames": frames, "fps": fps, "seconds": float(duration),
                "audio_seconds": seconds, "caption_count": speech["caption_count"]}
    except Exception:
        logger.exception("Motion and speech duration mismatch")
        raise


def plan(source, script, speech):
    try:
        source = Path(source).resolve(strict=True)
        _, result, _ = verified(source)
        return {"schema": "penny.motion-narration-plan/v1", "source": str(source),
                "source_trial_sha256": result["trial_sha256"], "video_sha256": result["video_sha256"],
                "native_size": [result["width"], result["height"]],
                "script": identify(script, "script"),
                "audio": identify(Path(speech)/"narration.wav", "audio"),
                "captions": identify(Path(speech)/"captions.srt", "captions"),
                "timing": timing(result, speech_preflight(script, speech)),
                "output_size": [1080, 1920], "motion": "generated_video",
                "owner_approved": False, "publication_authorized": False}
    except Exception:
        logger.exception("Motion narration plan refused")
        raise


def execute(row, expected, output):
    try:
        if fingerprint(row) != expected:
            raise ValueError("Exact motion plan digest required")
        root = Path(output)
        if not root.is_absolute() or root.parent.resolve(strict=True) != root.parent:
            raise ValueError("Require canonical private output parent")
        with worker_slot("penny"):
            _, result, clip = verified(Path(row["source"]))
            if (result["video_sha256"] != row["video_sha256"]
                    or result["trial_sha256"] != row["source_trial_sha256"]):
                raise ValueError("Motion checkpoint changed")
            root.mkdir(mode=0o700, exist_ok=False)
            write(root/"plan.json", row)
            (root/"source.mp4").write_bytes(clip)
            for key, name in (("script","script.json"),("audio","narration.wav"),("captions","captions.srt")):
                copy_exact(row[key], key, root/name)
            if timing(result, speech_preflight(root/"script.json", root)) != row["timing"]:
                raise ValueError("Staged speech timing changed")
            # Preserve the entire source animation. Scale and pad, never crop;
            # audio may only receive the bounded silence approved in the plan.
            duration = row["timing"]["seconds"]
            subprocess.run(["/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error", "-n",
                "-i", str(root/"source.mp4"), "-i", str(root/"narration.wav"),
                "-i", str(root/"captions.srt"), "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0",
                "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:white,setsar=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "aac",
                "-af", f"apad=whole_dur={duration:.9f}", "-c:s", "mov_text",
                "-metadata:s:s:0", "language=eng", "-movflags", "+faststart", str(root/"preview.mp4")],
                check=True, timeout=180)
            checked = inspect(root/"preview.mp4", root/"captions.srt", binary_dir="/opt/homebrew/bin",
                              narration=root/"narration.wav")
            probe = json.loads(subprocess.check_output(["/opt/homebrew/bin/ffprobe", "-v", "error",
                "-select_streams", "v:0", "-count_frames", "-show_streams", "-of", "json",
                str(root/"preview.mp4")], timeout=60))["streams"][0]
            if int(probe["nb_read_frames"]) != row["timing"]["frames"] or Fraction(probe["avg_frame_rate"]) != row["timing"]["fps"]:
                raise ValueError("Output motion frame inventory changed")
            if sha256((root/"source.mp4").read_bytes()).hexdigest() != row["video_sha256"]:
                raise ValueError("Staged video changed")
            report = {"schema": "penny.motion-narration-result/v1", "plan_sha256": expected,
                      "source_video_sha256": row["video_sha256"], "video": "preview.mp4",
                      "technical_inspection": checked, "native_size": row["native_size"],
                      "upscaled_for_preview": True, "state": "awaiting_owner",
                      "perceptual_review": "not_run", "owner_approved": False,
                      "publication_authorized": False}
            write(root/"result.json", report)
            return report
    except Exception:
        logger.exception("Motion narration assembly stopped; preserve all evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "script", "speech", "output"):
        parser.add_argument(name)
    parser.add_argument("--apply-plan-sha256")
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    row = plan(args.source, args.script, args.speech)
    print(json.dumps(execute(row, args.apply_plan_sha256, args.output) if args.apply_plan_sha256
                     else {"plan": row, "plan_sha256": fingerprint(row)}, indent=2))
