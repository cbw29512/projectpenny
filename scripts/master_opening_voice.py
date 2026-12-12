"""Two-pass loudness mastering of the exact owner-selected opening voice."""
import json
import logging
import math
from pathlib import Path
import subprocess
import wave

if __package__:
    from .qualify_storyteller import verify_reference
    from .animated_story_contract import story
else:
    from qualify_storyteller import verify_reference
    from animated_story_contract import story

logger = logging.getLogger(__name__)
FFMPEG = "/opt/homebrew/bin/ffmpeg"
TARGET = "loudnorm=I=-16:TP=-1.5:LRA=7"
STEREO = "aformat=channel_layouts=stereo,"


def run(args):
    try:
        return subprocess.run([FFMPEG, "-nostdin", "-hide_banner", *args],
                              capture_output=True, text=True, check=True, timeout=300)
    except subprocess.CalledProcessError as exc:
        logger.error("FFmpeg failed: %s", exc.stderr[-4000:])
        raise
    except Exception:
        logger.exception("FFmpeg execution failed")
        raise


def analysis(stderr):
    try:
        start, end = stderr.rfind("{"), stderr.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("Missing loudness measurement")
        raw = json.loads(stderr[start:end+1])
        fields = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
        result = {key: float(raw[key]) for key in fields}
        if not all(math.isfinite(value) for value in result.values()):
            raise ValueError("Non-finite loudness measurement")
        return result
    except Exception:
        logger.exception("Loudness measurement rejected")
        raise


def measure(path):
    return analysis(run(["-i", str(path), "-af", STEREO + TARGET +
                         ":print_format=json", "-f", "null", "-"]).stderr)


def validate_output(path, source_seconds):
    try:
        with wave.open(str(path), "rb") as src:
            if (src.getnchannels(), src.getsampwidth(), src.getframerate(),
                    src.getcomptype()) != (2, 2, 48000, "NONE"):
                raise ValueError("Unexpected mastered audio format")
            count = src.getnframes()
            if abs(count / 48000 - source_seconds) > 0.02:
                raise ValueError("Mastering altered narration duration")
        stats = measure(path)
        if abs(stats["input_i"] + 16) > 1 or stats["input_tp"] > -1.0:
            raise ValueError("Mastered voice outside loudness/peak contract")
        return {"samples": count, "seconds": count / 48000,
                "integrated_lufs": stats["input_i"], "true_peak_dbtp": stats["input_tp"]}
    except Exception:
        logger.exception("Mastered audio rejected")
        raise


def master_recording(reference, output):
    """Reuse the existing loudness contract for a verified scene recording."""
    try:
        reference, output = map(Path, (reference, output))
        with wave.open(str(reference), "rb") as src:
            duration = src.getnframes() / src.getframerate()
        stats = measure(reference)
        parameters = (("measured_I", "input_i"), ("measured_TP", "input_tp"),
                      ("measured_LRA", "input_lra"), ("measured_thresh", "input_thresh"),
                      ("offset", "target_offset"))
        filters = STEREO + TARGET + "".join(
            f":{arg}={stats[key]}" for arg, key in parameters) + ":linear=true"
        run(["-v", "error", "-n", "-i", str(reference), "-af", filters,
             "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(output)])
        return validate_output(output, duration)
    except Exception:
        logger.exception("Scene narration mastering stopped")
        raise


def master(storyboard, reference, transcript, output):
    try:
        reference,transcript=Path(reference),Path(transcript)
        verify_reference(reference,transcript,story(storyboard)["scenes"][0]["narration"])
        return master_recording(reference,output)
    except Exception:
        logger.exception("Opening narration mastering stopped")
        raise
