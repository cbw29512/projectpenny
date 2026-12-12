"""Independent owner-side technical check for long-form landscape animation."""
import argparse
from hashlib import sha256
import json
import logging
import math
from pathlib import Path
import subprocess
import textwrap

if __package__:
    from .inspect_private_video import cues
    from .animated_story_contract import story
else:
    from inspect_private_video import cues
    from animated_story_contract import story

logger = logging.getLogger(__name__)
MAX_VIDEO = 256 * 1024 * 1024


def digest(path, *, max_bytes=MAX_VIDEO):
    """Bound memory and reject oversized or symlinked media."""
    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing or symlinked artifact")
        h = sha256()
        size = 0
        with path.open("rb") as src:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                size += len(chunk)
                if size > max_bytes:
                    raise ValueError("Video exceeds inspection limit")
                h.update(chunk)
        if not size:
            raise ValueError("Empty media")
        return h.hexdigest()
    except Exception:
        logger.exception("Media digest failed")
        raise


def validate(probe, raw, data):
    """Check stream metadata and external caption content, not burned pixels."""
    try:
        streams = probe["streams"]
        by_type = {s["codec_type"]: s for s in streams}
        if len(streams) != 2 or set(by_type) != {"video", "audio"}:
            raise ValueError("Expected exactly one video and one audio stream")
        v, a = by_type["video"], by_type["audio"]
        if (v["codec_name"], v["width"], v["height"], a["codec_name"]) != (
                "h264", 1920, 1080, "aac"):
            raise ValueError("Incorrect landscape media format")
        duration = float(probe["format"]["duration"])
        if not math.isfinite(duration) or not 480 <= duration <= 900.2:
            raise ValueError("Incorrect long-form duration")
        for stream in (v, a):
            seconds = float(stream["duration"])
            if not math.isfinite(seconds) or abs(seconds - duration) > 1:
                raise ValueError("Audio/video duration mismatch")
        rows = cues(raw, max_cues=3000)
        expected = [line for scene in data["scenes"]
                    for line in textwrap.wrap(scene["narration"], width=78,
                                              break_long_words=False,
                                              break_on_hyphens=False)]
        if [line for _, _, line in rows] != expected:
            raise ValueError("External captions differ from approved narration")
        if rows[0][0] > 2 or any(right[0] - left[1] > 2
                                  for left, right in zip(rows, rows[1:])):
            raise ValueError("Unexpected caption timing gap")
        if abs(rows[-1][1] - round(duration * 1000)) > 1000:
            raise ValueError("Caption endpoint differs from media duration")
        return {"duration_ms": round(duration * 1000), "captions": len(rows),
                "width": 1920, "height": 1080}
    except Exception:
        logger.exception("Landscape media contract refused")
        raise


def inspect(video, captions, storyboard, expected_sha):
    try:
        video, captions = Path(video), Path(captions)
        before = digest(video)
        if before != expected_sha:
            raise ValueError("Delivered video differs from recorded render")
        if captions.is_symlink() or not captions.is_file():
            raise ValueError("Missing or symlinked captions")
        with captions.open("rb") as src:
            raw = src.read(65537)
        data = story(storyboard)
        probe = json.loads(subprocess.check_output(
            ["/usr/bin/ffprobe", "-v", "error", "-show_streams",
             "-show_format", "-of", "json", str(video.resolve())], timeout=30))
        result = validate(probe, raw, data)
        subprocess.run(["/usr/bin/ffmpeg", "-nostdin", "-v", "error", "-xerror",
                        "-i", str(video.resolve()), "-map", "0:v:0",
                        "-map", "0:a:0", "-f", "null", "-"], check=True, timeout=300)
        with captions.open("rb") as src:
            after = src.read(65537)
        if digest(video) != before or after != raw:
            raise ValueError("Media changed during inspection")
        return {**result, "schema": "penny.owner-landscape-inspection/v1",
                "video_sha256": before, "captions_sha256": sha256(raw).hexdigest(),
                "full_decode": True, "burned_caption_pixels_verified": False,
                "perceptual_review_complete": False, "native_accepted": False,
                "publication_authorized": False}
    except Exception:
        logger.exception("Independent landscape inspection failed")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("video", "captions", "storyboard", "expected_sha"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(inspect(args.video, args.captions, args.storyboard,
                             args.expected_sha), indent=2))


if __name__ == "__main__":
    main()
