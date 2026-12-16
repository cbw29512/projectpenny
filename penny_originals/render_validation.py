"""Validate the technical result contract once and carry verified digests forward."""
import logging
from dataclasses import dataclass
from pathlib import Path

from penny_originals.state_io import file_digest, load_json_object

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class ValidatedRender:
    video: Path
    captions: Path
    video_sha256: str
    captions_sha256: str


def inspect_render(render_root):
    """Verify unpublished assets and return paths plus the already checked checksums."""
    try:
        root = Path(render_root).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Render output must be a directory")
        result = load_json_object(root / "result.json", limit=1024 * 1024)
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
        video_hash, caption_hash = file_digest(video), file_digest(captions)
        if video_hash != inspection.get("video_sha256"):
            raise ValueError("Video SHA-256 does not match technical inspection")
        if caption_hash != inspection.get("captions_sha256"):
            raise ValueError("Captions SHA-256 does not match technical inspection")
        return ValidatedRender(video, captions, video_hash, caption_hash)
    except (OSError, ValueError, TypeError):
        LOG.exception("Completed render refused for owner review")
        raise
