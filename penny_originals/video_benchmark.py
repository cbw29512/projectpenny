"""Read-only inventory of Penny video candidates and reproducible media evidence."""
import argparse
import hashlib
import json
import logging
from pathlib import Path
import subprocess

LOG = logging.getLogger(__name__)


def digest(path):
    """Hash actual video bytes without loading a large render into memory."""
    try:
        h = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        LOG.exception("Cannot hash candidate %s", path)
        raise


def probe(path, ffprobe):
    """Inspect streams and duration; never modify the source file."""
    try:
        done = subprocess.run(
            [ffprobe, "-v", "error", "-show_streams", "-show_format",
             "-of", "json", str(path)],
            capture_output=True, text=True, check=True, timeout=45,
        )
        info = json.loads(done.stdout)
        streams = info.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), {})
        return {
            "duration_seconds": float(info["format"]["duration"]),
            "width": video.get("width"),
            "height": video.get("height"),
            "fps": video.get("avg_frame_rate"),
            "audio_present": any(s.get("codec_type") == "audio" for s in streams),
            "subtitle_present": any(s.get("codec_type") == "subtitle" for s in streams),
        }
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        LOG.exception("ffprobe failed for %s", path)
        raise


def inventory(root, ffprobe):
    """Return candidate records; failed probes remain visible as failures."""
    rows = []
    for path in sorted(root.rglob("*.mp4")):
        row = {"path": str(path), "status": "uninspected"}
        try:
            row.update(probe(path, ffprobe))
            row["sha256"] = digest(path)
            row["status"] = "inspected"
        except Exception as exc:
            LOG.error("Candidate rejected: %s (%s)", path, type(exc).__name__)
            row["status"] = "error"
            row["error_type"] = type(exc).__name__
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--ffprobe", default="/opt/homebrew/bin/ffprobe")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        if not args.root.is_dir():
            raise ValueError("Candidate directory does not exist")
        result = {"schema": "penny.video-benchmark-inventory/v1",
                  "candidates": inventory(args.root, args.ffprobe)}
        serialized = json.dumps(result, indent=2)
        if args.output:
            args.output.write_text(serialized + "\n", encoding="utf-8")
        else:
            print(serialized)
    except (OSError, ValueError):
        LOG.exception("Video inventory failed")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
