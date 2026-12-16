"""Normalize public video observations without inventing unavailable metrics."""
import logging
from datetime import datetime, timezone

LOG = logging.getLogger(__name__)


def normalize_video(raw: dict, source: str) -> dict:
    """Convert provider fields to one auditable research record."""
    try:
        video_id = raw.get("videoId") or raw.get("video_id")
        if not isinstance(video_id, str) or len(video_id) != 11:
            raise ValueError("Expected an 11-character YouTube video ID")
        views = raw.get("viewCount", raw.get("views"))
        if views is not None and (isinstance(views, bool) or int(views) < 0):
            raise ValueError("Invalid view count")
        return {
            "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "channel_id": raw.get("channelId"),
            "title": raw.get("videoTitle", raw.get("title")),
            "published_at": raw.get("videoPublishedAt"),
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "views": int(views) if views is not None else None,
            "subscribers": raw.get("subscriberCount"),
            "engagement_rate": raw.get("engagementRate"),
            "views_per_hour": raw.get("vph"),
            "source": source,
            "review_status": "unreviewed",
        }
    except (TypeError, ValueError, AttributeError):
        LOG.exception("Cannot normalize research observation from %s", source)
        raise


def unique_candidates(observations: list[dict]) -> list[dict]:
    """Deduplicate by stable video ID, preserving the latest observation."""
    try:
        by_id = {}
        for candidate in observations:
            by_id[candidate["video_id"]] = candidate
        return list(by_id.values())
    except (KeyError, TypeError):
        LOG.exception("Invalid candidate list")
        raise
