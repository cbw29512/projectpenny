"""Verify already-received artifact bytes against an immutable review manifest."""
from hashlib import sha256
import json
import logging
from types import MappingProxyType

from .common import canonical_bytes
from .request import validate_review_request

logger = logging.getLogger(__name__)


def verify_artifact_bytes(request, artifacts, *, limits, now):
    """Return a read-only mapping of validated bytes, never open a source path.

    The transport must enforce raw input limits before decoding. The trusted
    packaging adapter must separately enforce root allowlists and reject
    symlinks/special files. This layer cannot establish filesystem provenance.
    """
    try:
        # Snapshot caller-owned JSON and the mapping before validation/use.
        request = json.loads(canonical_bytes(request))
        if type(artifacts) is not dict or len(artifacts) > limits.max_artifacts:
            raise ValueError("Invalid artifact byte mapping")
        artifacts = dict(artifacts)
        validate_review_request(request, limits=limits, now=now)
        declared = {row["relative_path"]: row for row in request["artifacts"]}
        if artifacts.keys() != declared.keys():
            raise ValueError("Artifact set differs from manifest")
        verified = {}
        total = 0
        for path, descriptor in declared.items():
            raw = artifacts[path]
            if type(raw) is not bytes:
                raise ValueError("Artifact content must be immutable bytes")
            size = len(raw)
            total += size
            if size > limits.max_file_bytes or total > limits.max_total_bytes:
                raise ValueError("Actual artifact bytes exceed limits")
            if size != descriptor["size_bytes"]:
                raise ValueError("Artifact size mismatch")
            if sha256(raw).hexdigest() != descriptor["sha256"]:
                raise ValueError("Artifact content digest mismatch")
            verified[path] = raw
        return MappingProxyType(verified)
    except Exception as exc:
        logger.warning("QC bundle rejected (%s)", type(exc).__name__)
        raise
