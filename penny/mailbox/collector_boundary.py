"""Deployment preflight: separate receipt storage from private credentials.

This is an accidental-co-location guard, not an operating-system sandbox.
The service still needs a protected release tree and restricted filesystem.
"""
import logging
from pathlib import Path

from .ledger import Ledger

logger = logging.getLogger(__name__)


def isolated_ledger(root, config):
    try:
        directory = Path(root)
        # Do not create or change directories until the boundary is checked.
        if not directory.is_absolute() or not directory.is_dir():
            raise PermissionError("explicit existing receipt directory required")
        resolved = directory.resolve(strict=True)
        credentials = Path(config).resolve(strict=True)
        if credentials == resolved or resolved in credentials.parents:
            raise PermissionError("collector configuration must be outside receipts")
        # lexists semantics: even a broken symlink or directory with a reserved
        # credential name is unsafe. Refuse rather than relocate private files.
        for name in ("github.token", "mailbox.json", "operator.json"):
            entry = directory / name
            if entry.exists() or entry.is_symlink():
                raise PermissionError("credential-bearing receipt directory refused")
        return Ledger(directory)
    except Exception as exc:
        logger.error("Collector receipt boundary refused (%s)", type(exc).__name__)
        raise
