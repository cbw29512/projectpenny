"""Reviewer-only credential reference; shared task policy contains no bearer token.

This narrows application access. OS/Glassbox negative access qualification
remains mandatory because the native workers may share the gateway UID.
"""
from dataclasses import dataclass
import logging
from pathlib import Path

from .common import canonical_sha256, digest, exact_object
from .ollama_transport import strict_json
from .private_record import read_private_record

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReviewerReference:
    task_id: str
    credential_sha256: str
    root: Path


def parse_reference(row, *, task_id, policy_root, workspace, protected_paths):
    """Resolve a fixed sibling root without opening the reviewer credential."""
    try:
        exact_object(row, ("credential_sha256",), "remote reviewer reference")
        fingerprint = digest(row["credential_sha256"], "reviewer credential record")
        root = Path(policy_root).parent / ".penny-reviewer"
        if root.resolve(strict=False) != root or not root.is_absolute():
            raise ValueError("Noncanonical reviewer root")
        for value in (workspace, policy_root, *protected_paths):
            path = Path(value)
            if root.is_relative_to(path) or path.is_relative_to(root):
                raise ValueError("Reviewer credential root overlaps task storage")
        return ReviewerReference(task_id, fingerprint, root)
    except Exception as exc:
        logger.warning("Reviewer reference refused (%s)", type(exc).__name__)
        raise


def reviewer_key(task_id):
    return canonical_sha256({"board": "penny-business", "task_id": task_id,
                             "purpose": "remote-reviewer"})


def read_reviewer(reference):
    """Read only after the trusted runtime has authenticated a live QC claim."""
    try:
        if type(reference) is not ReviewerReference:
            raise ValueError("Explicit reviewer reference required")
        key = reviewer_key(reference.task_id)
        from hashlib import sha256
        raw = read_private_record(reference.root, key, max_bytes=16384)
        if sha256(raw).hexdigest() != reference.credential_sha256:
            raise ValueError("Reviewer credential record changed")
        row = strict_json(raw)
        exact_object(row, ("schema", "task_id", "remote"), "reviewer credential record")
        if row["schema"] != "penny.remote-reviewer/v1" or row["task_id"] != reference.task_id:
            raise ValueError("Reviewer credential identity mismatch")
        return row["remote"]
    except Exception as exc:
        logger.warning("Reviewer credential unavailable (%s)", type(exc).__name__)
        raise
