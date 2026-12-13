"""Owner-side inspection of an existing local preview, not a native QC receipt."""
import argparse
from hashlib import sha256
import json
import logging
import math
from pathlib import Path
import re
import subprocess
import wave

logger = logging.getLogger(__name__)
TIMING = re.compile(r"(\d{2}):([0-5]\d):([0-5]\d),(\d{3})")
MAX_BYTES = 64 * 1024 * 1024


def millis(value):
    match = TIMING.fullmatch(value)
    if not match:
        raise ValueError("Invalid SRT timestamp")
    h, m, s, ms = map(int, match.groups())
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def cues(raw, *, max_cues=60):
    """Require nonoverlapping, ordered captions with nonempty text."""
    if len(raw) > 65536:
        raise ValueError("Caption byte limit exceeded")
    rows = []
    for block in re.split(r"\n[ \t]*\n", raw.decode("utf-8-sig").replace("\r\n", "\n").strip()):
        lines = block.splitlines()
        if len(lines) < 3 or lines[0] != str(len(rows) + 1):
            raise ValueError("Invalid caption sequence")
        start, end = map(millis, lines[1].split(" --> "))
        if end <= start or (rows and start < rows[-1][1]):
            raise ValueError("Invalid or overlapping caption interval")
        body = "\n".join(lines[2:])
        if not body.strip():
            raise ValueError("Empty caption")
        rows.append((start, end, body))
    if not 1 <= len(rows) <= max_cues:
        raise ValueError("Caption count outside pilot bounds")
    return rows


def compare(expected, actual, duration_ms, *, max_cues=60):
    a, b = cues(expected,max_cues=max_cues), cues(actual,max_cues=max_cues)
    if len(a) != len(b):
        raise ValueError("Embedded caption count differs")
    for left, right in zip(a, b):
        if (left[2] != right[2] or abs(left[0]-right[0]) > 2
                or abs(left[1]-right[1]) > 2):
            raise ValueError("Embedded caption text or timing differs")
    if max(a[-1][1], b[-1][1]) > duration_ms + 2:
        raise ValueError("Captions extend beyond video")
    return len(a)


def run(args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=120).stdout


def inspect(video, srt, *, aspect="9:16", binary_dir="/usr/bin", narration=None):
    """Check actual local preview bytes with trusted host executables."""
    try:
        if aspect not in ("9:16", "16:9") or binary_dir not in ("/usr/bin", "/opt/homebrew/bin"):
            raise ValueError("Unsupported inspection configuration")
        width, height = (1080, 1920) if aspect == "9:16" else (1920, 1080)
        ffmpeg, ffprobe = (str(Path(binary_dir)/name) for name in ("ffmpeg","ffprobe"))
        video, srt = Path(video), Path(srt)
        for path, limit in ((video, MAX_BYTES), (srt, 65536)):
            if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= limit:
                raise ValueError("Missing or oversized preview artifact")
        raw = video.read_bytes()
        expected = srt.read_bytes()
        probe = json.loads(run([ffprobe, "-v", "error",
            "-show_streams", "-show_format", "-of", "json", str(video.resolve())]))
        streams = probe["streams"]
        by_type = {row["codec_type"]: row for row in streams}
        if len(streams) != 3 or set(by_type) != {"video", "audio", "subtitle"}:
            raise ValueError("Expected one video, audio and subtitle stream")
        v, a, s = (by_type[k] for k in ("video", "audio", "subtitle"))
        if (v["codec_name"], v["width"], v["height"], a["codec_name"], s["codec_name"]) != (
                "h264", width, height, "aac", "mov_text"):
            raise ValueError("Unexpected video format")
        duration = float(probe["format"]["duration"])
        if not math.isfinite(duration) or not 0 < duration <= 180.1:
            raise ValueError("Invalid pilot duration")
        if narration is not None:
            with wave.open(str(narration), "rb") as src:
                expected_seconds = src.getnframes()/src.getframerate()
            if abs(duration-expected_seconds)>0.25:
                raise ValueError("Final duration differs from prepared narration")
        actual = run([ffmpeg, "-nostdin", "-v", "error",
                      "-i", str(video.resolve()), "-map", "0:s:0", "-f", "srt", "-"])
        count = compare(expected, actual, round(duration * 1000))
        run([ffmpeg, "-nostdin", "-v", "error", "-xerror",
             "-i", str(video.resolve()), "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"])
        if video.read_bytes() != raw or srt.read_bytes() != expected:
            raise ValueError("Preview changed during inspection")
        return {"schema":"penny.owner-media-inspection/v1", "status":"passed",
                "video_sha256":sha256(raw).hexdigest(), "captions_sha256":sha256(expected).hexdigest(),
                "duration_ms":round(duration*1000), "captions":count,
                "width":width, "height":height, "full_decode":True, "production_authorized":False}
    except Exception:
        logger.exception("Owner media inspection stopped")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    parser.add_argument("captions")
    parser.add_argument("--aspect", choices=("9:16","16:9"), default="9:16")
    parser.add_argument("--binary-dir", choices=("/usr/bin","/opt/homebrew/bin"), default="/usr/bin")
    parser.add_argument("--narration")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        print(json.dumps(inspect(args.video, args.captions, aspect=args.aspect,
                                 binary_dir=args.binary_dir, narration=args.narration), sort_keys=True))
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
