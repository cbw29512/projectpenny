"""Submit an existing Penny motion-story deliverable to owner review."""
import argparse
import hashlib
import json
import logging
import subprocess
from pathlib import Path

from penny_originals.prepare_review import prepare
from penny_originals.learning_store import record_failure
from penny_originals.revision_link import make_revision

LOG = logging.getLogger(__name__)


def digest(path):
    try:
        value = hashlib.sha256()
        with Path(path).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                value.update(chunk)
        return value.hexdigest()
    except OSError:
        LOG.exception("Cannot hash completed render asset: %s", path)
        raise


def validate_render(render_root):
    """Accept only a completed, technically validated, unpublished motion story."""
    try:
        root = Path(render_root).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Render output must be a directory")
        result_path = root / "result.json"
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if result.get("schema") != "penny.motion-story-result/v1":
            raise ValueError("Unsupported Penny motion-story result schema")
        if result.get("state") != "awaiting_owner":
            raise ValueError("Render is not waiting for owner review")
        if result.get("owner_approved") is not False:
            raise ValueError("Render must not contain prior owner approval")
        if result.get("publication_authorized") is not False:
            raise ValueError("Render must never authorize publication")
        inspection = result.get("technical_inspection")
        if not isinstance(inspection, dict) or inspection.get("status") != "passed":
            raise ValueError("Technical media inspection did not pass")
        if inspection.get("production_authorized") is not False:
            raise ValueError("Technical inspection must not authorize production")
        video_name = result.get("video")
        if not isinstance(video_name, str) or Path(video_name).is_absolute():
            raise ValueError("Result must identify a relative video path")
        video = (root / video_name).resolve(strict=True)
        if root not in video.parents or not video.is_file() or video.suffix.lower() != ".mp4":
            raise ValueError("Result video must be an MP4 inside the render directory")
        captions = (root / "captions.srt").resolve(strict=True)
        if root not in captions.parents or not captions.is_file():
            raise ValueError("Real captions.srt is required inside the render directory")
        if digest(video) != inspection.get("video_sha256"):
            raise ValueError("Video SHA-256 does not match technical inspection")
        if digest(captions) != inspection.get("captions_sha256"):
            raise ValueError("Captions SHA-256 does not match technical inspection")
        return video, captions
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        LOG.exception("Completed render refused for owner review")
        raise


def submit(render_root, queue_root, job_id, title, parent_job_id=None, task_id=None):
    """Create a new immutable review package from an existing render."""
    try:
        video, captions = validate_render(render_root)
        if bool(parent_job_id) != bool(task_id):
            raise ValueError("Revision requires both --parent-job-id and --task-id")
        revision = (make_revision(queue_root, parent_job_id, job_id, task_id, video, captions)
                    if parent_job_id else None)
        return prepare(video, captions, queue_root, job_id, title,
                       "/opt/homebrew/bin/ffmpeg", "/opt/homebrew/bin/ffprobe", revision=revision)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
        LOG.exception("Could not submit Penny render to owner review")
        try:
            record_failure(queue_root, job_id, "submission_failure",
                           type(exc).__name__ + ": " + str(exc)[:1800])
        except (OSError, ValueError, TypeError):
            LOG.exception("Failure evidence store unavailable; original submission exception retained")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-root", required=True, type=Path)
    parser.add_argument("--queue-root", required=True, type=Path)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--parent-job-id")
    parser.add_argument("--task-id")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        package = submit(args.render_root, args.queue_root, args.job_id, args.title, args.parent_job_id, args.task_id)
        print(str(package))
    except (OSError, ValueError, TypeError):
        LOG.exception("Penny owner-review submission failed")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
