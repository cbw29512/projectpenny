"""Owner-only browser credential preparation for held native policy publication.

This is not commissioning evidence or permission to release a task. The
existing stopped-gateway maintenance boundary remains mandatory.
"""
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)


def prepare_browser_credential(reference, stage, *, protected_paths, commissioning=None):
    """Validate existing or staged exact credentials without writing anything."""
    try:
        from penny.qc.browser_credentials import (
            BrowserReference, browser_key, read_browser_reference)
        from penny.qc.private_record import open_private_root, read_private_record
        from penny.qc.browser_commissioning import verify_credentials
        if type(reference) is not BrowserReference:
            raise ValueError("Explicit browser reference required")
        stage = Path(stage)
        root = reference.root
        if stage.is_relative_to(root) or root.is_relative_to(stage):
            raise ValueError("Browser credential staging overlaps live root")
        os.close(open_private_root(root))
        protected = (*protected_paths, stage, root)
        try:
            cfg = read_browser_reference(reference, protected_paths=protected)
            if commissioning is not None:
                verify_credentials(commissioning, cfg)
            return None
        except FileNotFoundError:
            staged = BrowserReference(reference.task_id,
                                      reference.credential_sha256, stage)
            cfg = read_browser_reference(staged, protected_paths=protected)
            if commissioning is not None:
                verify_credentials(commissioning, cfg)
            raw = read_private_record(stage, browser_key(reference.task_id),
                                      max_bytes=16384)
            from hashlib import sha256
            if sha256(raw).hexdigest() != reference.credential_sha256:
                raise ValueError("Staged browser credential changed")
            return raw
    except Exception as exc:
        logger.warning("Held browser credential preparation refused (%s)",
                       type(exc).__name__)
        raise


def publish_browser_credential(reference, raw, *, protected_paths, commissioning=None):
    """Publish only within the caller's stopped maintenance window."""
    try:
        from hashlib import sha256
        from penny.qc.browser_credentials import browser_key, read_browser_reference
        from penny.qc.private_record import persist_private_record
        if raw is not None:
            if type(raw) is not bytes or sha256(raw).hexdigest() != reference.credential_sha256:
                raise ValueError("Browser credential digest differs")
            persist_private_record(reference.root, browser_key(reference.task_id), raw)
        cfg = read_browser_reference(reference,
            protected_paths=(*protected_paths, reference.root))
        if commissioning is not None:
            from penny.qc.browser_commissioning import verify_credentials
            verify_credentials(commissioning, cfg)
        return cfg
    except Exception as exc:
        logger.warning("Held browser credential publication refused (%s)",
                       type(exc).__name__)
        raise
