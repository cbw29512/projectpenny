"""Bounded HTTP byte-range streaming for isolated owner-review assets."""
import logging
import mimetypes
import os
import re
from pathlib import Path

LOG = logging.getLogger(__name__)
MAX_RANGE = 16 * 1024 * 1024
ASSETS = ("video", "contact_sheet", "captions", "technical_report")


def safe_asset(root, relative):
    """Resolve listed media inside the package; do not follow escaping symlinks."""
    try:
        base = Path(root).resolve(strict=True)
        candidate = (base / relative).resolve(strict=True)
        if not candidate.is_file() or base not in candidate.parents:
            raise ValueError("Review asset outside package")
        return candidate
    except (OSError, ValueError):
        LOG.warning("Unsafe or missing review asset")
        raise


def review_assets_available(package, record):
    """Check that the review can be opened, without re-rendering or hashing media."""
    try:
        for key in ASSETS:
            path = safe_asset(package, record[key])
            # Empty caption files can represent a silent video; other assets cannot.
            if key != "captions" and path.stat().st_size == 0:
                raise ValueError("Empty review asset: " + key)
        return True
    except (OSError, ValueError, TypeError, KeyError):
        LOG.warning("Review assets unavailable for %s", record.get("job_id"))
        return False


def byte_range(header, size):
    """Accept a single normal, open-ended, or suffix byte range."""
    if size < 1:
        raise ValueError("Review asset is empty")
    if not header:
        return 0, size - 1
    match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", header)
    if not match or not any(match.groups()):
        raise ValueError("Unsupported byte range")
    first, last = match.groups()
    if first:
        start = int(first)
        end = min(int(last), size - 1) if last else size - 1
    else:
        suffix = int(last)
        if suffix == 0:
            raise ValueError("Empty suffix range")
        start, end = max(0, size - min(suffix, MAX_RANGE)), size - 1
    if start >= size or start > end:
        raise ValueError("Unsatisfiable byte range")
    return start, min(end, start + MAX_RANGE - 1)


def stream_asset(handler, package, record, relative, head=False):
    """Block closed rejected outputs even if physical cleanup is still pending."""
    if record["state"] == "DISAPPROVED" or relative not in (record[key] for key in ASSETS):
        raise ValueError("Asset is not available in this review state")
    path = safe_asset(package, relative)
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        header = handler.headers.get("Range")
        try:
            start, end = byte_range(header, size)
        except ValueError:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{size}")
            handler.send_header("Content-Length", "0")
            handler.send_header("Cache-Control", "no-store")
            handler.end_headers()
            return
        length = end - start + 1
        handler.send_response(206 if header else 200)
        handler.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        handler.send_header("Content-Length", str(length))
        handler.send_header("Accept-Ranges", "bytes")
        if header:
            handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.end_headers()
        if head:
            return
        stream.seek(start)
        remaining = length
        try:
            while remaining:
                chunk = stream.read(min(65536, remaining))
                if not chunk:
                    break
                handler.wfile.write(chunk)
                remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            LOG.debug("Browser closed a media stream")
