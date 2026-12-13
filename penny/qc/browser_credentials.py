"""Reviewer-only reference for the browser execution route.

A producer policy exposes only a digest, never the SSH credential paths.
Commissioning remains an owner-controlled prerequisite, not a model claim.
"""
from dataclasses import dataclass
from hashlib import sha256
import logging
from pathlib import Path

from .browser_ssh import parse_browser_link
from .common import canonical_sha256, digest, exact_object
from .ollama_transport import strict_json
from .private_record import read_private_record

logger=logging.getLogger(__name__)


@dataclass(frozen=True)
class BrowserReference:
    task_id: str
    credential_sha256: str
    root: Path


def browser_key(task_id):
    return canonical_sha256({"board":"penny-business","task_id":task_id,
                             "purpose":"browser-reviewer"})


def parse_browser_reference(row, *, task_id, policy_root, protected_paths):
    try:
        exact_object(row,("credential_sha256",),"browser reference")
        fingerprint=digest(row["credential_sha256"],"browser credential record")
        root=Path(policy_root).parent/".penny-browser-reviewer"
        if not root.is_absolute() or root.resolve(strict=False)!=root:
            raise ValueError("Noncanonical browser reviewer root")
        for item in (policy_root,*protected_paths):
            p=Path(item)
            if root.is_relative_to(p) or p.is_relative_to(root):
                raise ValueError("Browser credential root overlaps task storage")
        return BrowserReference(task_id,fingerprint,root)
    except Exception:
        logger.warning("Browser reviewer reference refused")
        raise


def read_browser_reference(reference, *, protected_paths):
    """Read only inside the authenticated QC claim."""
    try:
        if type(reference) is not BrowserReference:
            raise ValueError("Protected browser reviewer reference required")
        raw=read_private_record(reference.root,browser_key(reference.task_id),max_bytes=16384)
        if sha256(raw).hexdigest()!=reference.credential_sha256:
            raise ValueError("Browser credential record differs")
        row=exact_object(strict_json(raw),("schema","task_id","link"),"browser credential record")
        if row["schema"]!="penny.browser-reviewer/v1" or row["task_id"]!=reference.task_id:
            raise ValueError("Browser credential identity differs")
        return parse_browser_link(row["link"],protected_paths=protected_paths)
    except Exception as exc:
        logger.warning("Browser reviewer credential unavailable (%s)",type(exc).__name__)
        raise
