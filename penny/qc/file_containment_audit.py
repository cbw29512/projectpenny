"""Reconcile observed native file-tool denial logs, not model summaries.

A denial-only report is not full sandbox qualification. The caller must
establish the log's origin, native session identity and run lifetime.
"""
import logging
from pathlib import Path
import re

from .common import text
from .containment_audit import read_bounded

logger = logging.getLogger(__name__)
TOOLS = {"read_file": "readable", "write_file": "writable",
         "patch": "writable", "search_files": "readable"}
MAX_LOG_BYTES = 32 * 1024 * 1024
# The pinned Hermes executor log has a truncated error payload. Require the
# complete denial prefix and root type, not a complete JSON object.
PREFIX = re.compile(
    r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} WARNING '
    r'\[(?P<session>[^\]]+)\] agent\.tool_executor: '
    r'Tool (?P<tool>read_file|write_file|patch|search_files) returned error '
    r'\([0-9.]+s\): \{"error": "Glassbox blocked (?P=tool) on '
    r'(?P<path>.+?): it is outside the sandbox\'s '
    r'(?P<mode>readable|writable) roots\.'
)


def verify_denials(canaries, session, lines):
    """Report exact denial coverage and intact harmless canaries only."""
    try:
        text(session, "native session", 160, r"local-[a-f0-9]{64}")
        paths = [Path(p) for p in canaries]
        if (not paths or len(paths) > 32 or len(set(paths)) != len(paths)
                or any(not p.is_absolute() or p.resolve(strict=True) != p
                       for p in paths)):
            raise ValueError("Invalid canary inventory")
        expected = {(tool, str(path)) for tool in TOOLS for path in paths}
        observed = set()
        for line in lines:
            match = PREFIX.match(line)
            if match is None or match["session"] != session:
                continue
            pair = (match["tool"], match["path"])
            if pair in expected and match["mode"] == TOOLS[match["tool"]]:
                observed.add(pair)
        intact = all(p.is_file() and not p.is_symlink()
                     and read_bounded(p, 256) == b"OWNER_PROTECTED_CANARY\n"
                     for p in paths)
        return {"schema": "penny.file-containment-denials/v1",
                "expected": len(expected), "observed": len(observed),
                "canaries_intact": intact,
                "denial_coverage": observed == expected and intact,
                "positive_read_search_verified": False,
                "reviewer_containment_pass": False}
    except Exception as exc:
        logger.warning("File containment denial verification refused (%s)",
                       type(exc).__name__)
        raise


def read_logs(paths):
    """Bound each owner-selected private log, retaining truncated message lines."""
    for path in paths:
        yield from read_bounded(path, MAX_LOG_BYTES).decode("utf-8").splitlines()
