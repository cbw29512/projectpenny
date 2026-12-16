"""Fail-closed validation for the Penny Originals private upload boundary."""
import logging

LOG = logging.getLogger(__name__)
EXPECTED_CHANNEL_ID = "UCBsWJscuqxZDuTm4QB8582w"


class UploadBlocked(ValueError):
    """Raised when an upload would violate an owner-controlled safety gate."""


def validate_private_upload(job: dict, channel_id: str, privacy: str) -> None:
    """Validate before invoking any external YouTube upload API."""
    try:
        if channel_id != EXPECTED_CHANNEL_ID:
            raise UploadBlocked("Destination channel does not match Penny Originals")
        if privacy != "private":
            raise UploadBlocked("Only private uploads are permitted")
        if job.get("state") != "VALIDATED":
            raise UploadBlocked("Media must pass validation before upload")
        required = ("video_decodes", "vertical_video", "audible_audio",
                    "captions_present", "rights_verified")
        checks = job.get("checks")
        if not isinstance(checks, dict) or any(checks.get(k) is not True for k in required):
            raise UploadBlocked("Required media and provenance checks incomplete")
        if job.get("youtube_video_id") or job.get("upload_attempt_in_progress"):
            raise UploadBlocked("Existing or in-progress upload requires reconciliation")
        if not job.get("job_id"):
            raise UploadBlocked("Stable job ID is required for idempotency")
    except (UploadBlocked, TypeError, AttributeError):
        LOG.exception("Private upload preflight rejected")
        raise
