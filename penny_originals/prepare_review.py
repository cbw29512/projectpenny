"""Prepare a completed Penny render as an isolated owner-review package."""
import argparse
import json
import logging
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from penny_originals.owner_review import create_package, validate_package
from penny_originals.state_io import file_digest as sha256, atomic_json

LOG = logging.getLogger(__name__)
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def prepare(video, captions, queue_root, job_id, title, ffmpeg, ffprobe, revision=None, verified=None):
    """Copy inputs, generate a contact sheet and create review metadata."""
    package = Path(queue_root).expanduser().resolve() / job_id
    source_video = Path(video).expanduser().resolve(strict=True)
    source_captions = Path(captions).expanduser().resolve(strict=True)
    if not JOB_ID.fullmatch(job_id):
        raise ValueError("Job ID must contain only letters, digits, underscore or hyphen")
    if not source_video.is_file() or source_video.suffix.lower() != ".mp4":
        raise ValueError("Review source must be an MP4 file")
    if not source_captions.is_file():
        raise ValueError("A real captions file is required; do not silently invent captions")
    if package.exists():
        raise FileExistsError("Review package already exists: %s" % package)
    package.parent.mkdir(parents=True, exist_ok=True)
    package.mkdir(mode=0o700)
    try:
        video_target = package / "candidate.mp4"
        captions_target = package / "captions.srt"
        sheet_target = package / "contact-sheet.jpg"
        report_target = package / "technical-report.json"
        shutil.copy2(str(source_video), str(video_target))
        shutil.copy2(str(source_captions), str(captions_target))
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(video_target), "-vf",
             "fps=1/5,scale=320:180:force_original_aspect_ratio=decrease,"
             "pad=320:180:(ow-iw)/2:(oh-ih)/2,tile=3x3",
             "-frames:v", "1", str(sheet_target)],
            check=True, capture_output=True, text=True, timeout=180,
        )
        if not sheet_target.is_file() or sheet_target.stat().st_size == 0:
            raise ValueError("FFmpeg did not produce a contact sheet")
        probe = subprocess.run(
            [ffprobe, "-v", "error", "-show_streams", "-show_format",
             "-of", "json", str(video_target)],
            check=True, capture_output=True, text=True, timeout=45,
        )
        metadata = json.loads(probe.stdout)
        streams = metadata.get("streams", [])
        video_stream = next((item for item in streams if item.get("codec_type") == "video"), None)
        if video_stream is None:
            raise ValueError("Candidate contains no video stream")
        report = {
            "schema": "penny.review-technical-report/v1",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_path": str(source_video),
            "source_sha256": verified.video_sha256 if verified else sha256(source_video),
            "review_copy_sha256": sha256(video_target),
            "captions_sha256": sha256(captions_target),
            "duration_seconds": float(metadata["format"]["duration"]),
            "width": video_stream.get("width"),
            "height": video_stream.get("height"),
            "audio_present": any(item.get("codec_type") == "audio" for item in streams),
            "subtitle_stream_present": any(item.get("codec_type") == "subtitle" for item in streams),
        }
        if verified is not None:
            if verified.video != source_video or verified.captions != source_captions:
                raise ValueError("Verified render paths do not match preparation inputs")
            if verified.captions_sha256 != report["captions_sha256"]:
                raise ValueError("Caption bytes changed after technical validation")
        if report["source_sha256"] != report["review_copy_sha256"]:
            raise ValueError("Review copy does not match submitted render")
        if revision is not None and (revision["replacement_video_sha256"] != report["review_copy_sha256"]
                                     or revision["replacement_captions_sha256"] != report["captions_sha256"]):
            raise ValueError("Replacement media changed during review preparation")
        report_target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        record = create_package(
            job_id, title, video_target.name, sheet_target.name,
            captions_target.name, report_target.name,
        )
        if revision is not None:
            record["revision"] = revision
            validate_package(record)
        atomic_json(package / "review.json", record)
        return package
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        LOG.exception("Could not prepare owner review package %s", package)
        shutil.rmtree(str(package), ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--captions", required=True, type=Path)
    parser.add_argument("--queue-root", required=True, type=Path)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--ffmpeg", default="/opt/homebrew/bin/ffmpeg")
    parser.add_argument("--ffprobe", default="/opt/homebrew/bin/ffprobe")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        package = prepare(args.video, args.captions, args.queue_root, args.job_id,
                          args.title, args.ffmpeg, args.ffprobe)
        print(str(package))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        LOG.exception("Owner review preparation failed")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
