"""Private immutable submission envelope; no queue or task authority."""
import base64
import logging
import os
from pathlib import Path
import stat

from .bundle import verify_artifact_bytes
from .common import (ValidationLimits, canonical_bytes, canonical_sha256,
                     digest, exact_object)
from .ollama_transport import strict_json
from .request import validate_review_request
from .private_record import open_private_root, persist_private_record

logger = logging.getLogger(__name__)


def archive_submission(root, request, artifacts, *, limits, now):
    """Persist exact verified bytes before native handoff; exact replay only."""
    try:
        request = strict_json(canonical_bytes(request))
        verified = verify_artifact_bytes(request, dict(artifacts), limits=limits, now=now)
        request_hash = canonical_sha256(request)
        raw = canonical_bytes({"schema": "penny.submission-archive/v1",
            "request": request, "artifacts_base64": {
                path: base64.b64encode(data).decode("ascii")
                for path, data in verified.items()}})
        return persist_private_record(root, request_hash, raw)
    except Exception as exc:
        logger.warning("Submission archive refused (%s)", type(exc).__name__)
        raise

def load_submission(root, request_hash, *, limits, now):
    """Load only a native-selected digest, verify canonical envelope and bytes."""
    try:
        digest(request_hash, "archived request digest")
        if not isinstance(limits, ValidationLimits):
            raise ValueError("Explicit archive limits required")
        root_fd = open_private_root(root)
        try:
            # Request and repeated path keys plus padded base64 and JSON overhead.
            cap = (2 * limits.max_payload_bytes + 4 * limits.max_total_bytes
                   + 16 * limits.max_artifacts + 1024)
            fd = os.open(request_hash + ".json",
                         os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
            with os.fdopen(fd, "rb") as stream:
                before = os.fstat(stream.fileno())
                if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                        or before.st_mode & 0o077 or before.st_nlink != 1
                        or before.st_size > cap):
                    raise ValueError("Unsafe or oversized archived submission")
                raw = stream.read(cap + 1)
                after = os.fstat(stream.fileno())
                if (len(raw) != before.st_size or len(raw) > cap
                        or (before.st_mtime_ns, before.st_ctime_ns, before.st_size) !=
                           (after.st_mtime_ns, after.st_ctime_ns, after.st_size)):
                    raise ValueError("Archived submission changed during read")
        finally:
            os.close(root_fd)
        row = exact_object(strict_json(raw),
            ("schema", "request", "artifacts_base64"), "archive envelope")
        if row["schema"] != "penny.submission-archive/v1" or canonical_bytes(row) != raw:
            raise ValueError("Invalid or noncanonical archive envelope")
        request = validate_review_request(row["request"], limits=limits, now=now)
        if canonical_sha256(request) != request_hash:
            raise ValueError("Archived request digest mismatch")
        encoded = row["artifacts_base64"]
        declared = {a["relative_path"]: a["size_bytes"] for a in request["artifacts"]}
        if type(encoded) is not dict or encoded.keys() != declared.keys():
            raise ValueError("Archived artifact set mismatch")
        artifacts = {}
        for path, size in declared.items():
            value = encoded[path]
            if type(value) is not str or len(value) != 4 * ((size + 2) // 3):
                raise ValueError("Archived artifact encoding size mismatch")
            data = base64.b64decode(value, validate=True)
            if base64.b64encode(data).decode("ascii") != value:
                raise ValueError("Noncanonical artifact encoding")
            artifacts[path] = data
        verified = verify_artifact_bytes(request, artifacts, limits=limits, now=now)
        return request, verified
    except Exception as exc:
        logger.warning("Submission archive load refused (%s)", type(exc).__name__)
        raise
