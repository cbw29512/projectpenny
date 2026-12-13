"""Preserve incomplete caption evidence before one isolated recovery attempt."""
import logging
from pathlib import Path

logger=logging.getLogger(__name__)


def archive_incomplete(target):
    """Caller holds the existing shared worker slot; never archive a report."""
    try:
        target=Path(target)
        if target.is_symlink() or not target.is_dir():
            raise ValueError("Unsafe partial caption directory")
        report=target/"report.json"
        if report.exists() or report.is_symlink():
            raise ValueError("Existing caption report must be verified, not replaced")
        archive=target.with_name(target.name+".incomplete-1")
        if archive.exists() or archive.is_symlink():
            raise ValueError("Caption recovery already attempted; inspect both directories")
        target.rename(archive)
        logger.warning("Preserved incomplete caption evidence at %s",archive)
        return archive
    except Exception:
        logger.exception("Caption recovery refused")
        raise


def archive_timing_failure(target,script,duration):
    """One new attempt only for a demonstrated, now-repairable timing defect.

    Old transcription is diagnostic only; the next run binds fresh observed
    output to the exact checked audio and records the normalization.
    """
    try:
        from scripts.caption_timing import normalize
        from scripts.reuse_mpt_subtitles import validate
        from scripts.remux_timed_subtitles import checked_bytes
        target=Path(target)
        if target.is_symlink() or not target.is_dir():
            raise ValueError("Unsafe timing recovery directory")
        report=target/"report.json"
        if report.exists() or report.is_symlink():
            raise ValueError("Existing report cannot be replaced")
        raw=checked_bytes(target/"transcribed.srt",65536)
        normalized=normalize(raw)
        if normalized==raw:
            raise ValueError("No demonstrated zero-duration timing defect")
        validate(normalized,script,duration)
        archive=target.with_name(target.name+".timing-repair-1")
        if archive.exists() or archive.is_symlink():
            raise ValueError("Timing recovery already attempted")
        target.rename(archive)
        logger.warning("Preserved demonstrated timing failure at %s",archive)
        return archive
    except Exception:
        logger.exception("Timing-specific recovery refused")
        raise
