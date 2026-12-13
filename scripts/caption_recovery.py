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
