"""Restricted POSIX artifact reader for the existing immutable QC request.

The caller supplies an independently authorized canonical workspace and exact
artifact allowlist. This is a read-only ingestion step, not an identity
provider, sandbox, scheduler transition, or trusted execution receipt.
"""
from contextlib import ExitStack
import json
import logging
import os
from pathlib import Path
import stat

from .bundle import verify_artifact_bytes
from .common import canonical_bytes, relative_path
from .request import validate_review_request

logger = logging.getLogger(__name__)


def _open_directory(parent, name, stack):
    # Walk one segment at a time: never follow an intermediate symlink.
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                 dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _read_artifact(root_fd, path, declared_size, limit):
    with ExitStack() as stack:
        parent = root_fd
        parts = path.split("/")
        for part in parts[:-1]:
            parent = _open_directory(parent, part, stack)
        # NONBLOCK prevents a FIFO from hanging the reviewer before fstat.
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=parent)
        stack.callback(os.close, fd)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ValueError("Artifact must be a regular, unshared file")
        if before.st_size != declared_size or before.st_size > limit:
            raise ValueError("Artifact size differs from submitted manifest")
        # Read no more than the declared byte count plus one.
        remaining = declared_size + 1
        chunks = []
        while remaining:
            block = os.read(fd, min(65536, remaining))
            if not block:
                break
            chunks.append(block)
            remaining -= len(block)
        raw = b"".join(chunks)
        if len(raw) != declared_size or _identity(before) != _identity(os.fstat(fd)):
            raise ValueError("Artifact changed during capture")
        return raw


def capture_artifacts(request, *, approved_workspace, approved_paths, limits, now):
    """Capture exact submitted bytes or refuse the entire package.

    Trust the owner/runtime workspace and path allowlist, never values from
    the producer's request. The manifest is validated before opening files;
    captured bytes are independently hashed through the existing bundle gate.
    Reviewers must consume the returned bytes rather than reopening paths.
    """
    try:
        request = json.loads(canonical_bytes(request))
        validate_review_request(request, limits=limits, now=now)
        if type(approved_paths) is not frozenset or not approved_paths:
            raise ValueError("Missing trusted artifact allowlist")
        allowed = {relative_path(path, limits) for path in approved_paths}
        descriptors = {row["relative_path"]: row for row in request["artifacts"]}
        if set(descriptors) != allowed:
            raise ValueError("Submitted artifacts differ from approved allowlist")
        root = Path(approved_workspace)
        if not root.is_absolute() or root == Path("/") or root.resolve(strict=True) != root:
            raise ValueError("Approved workspace must be an absolute canonical directory")
        if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
            raise ValueError("Secure POSIX directory-relative open unavailable")
        with ExitStack() as stack:
            fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, fd)
            for part in root.parts[1:]:
                fd = _open_directory(fd, part, stack)
            captured = {
                path: _read_artifact(fd, path, row["size_bytes"], limits.max_file_bytes)
                for path, row in descriptors.items()
            }
        return verify_artifact_bytes(request, captured, limits=limits, now=now)
    except Exception as exc:
        logger.warning("QC workspace capture rejected (%s)", type(exc).__name__)
        raise

def snapshot_workspace(workspace, approved_paths, *, limits):
    """Read an exact bounded allowlist before a manifest exists.

    Same directory-relative no-follow reader as the existing QC capture.
    The trusted runtime must quiesce producer writes across the submission.
    """
    try:
        if (type(approved_paths) is not frozenset or not approved_paths
                or len(approved_paths) > limits.max_artifacts):
            raise ValueError("Invalid approved snapshot paths")
        root = Path(workspace)
        if not root.is_absolute() or root == Path("/") or root.resolve(strict=True) != root:
            raise ValueError("Noncanonical snapshot workspace")
        captured, total = {}, 0
        with ExitStack() as stack:
            fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, fd)
            for part in root.parts[1:]:
                fd = _open_directory(fd, part, stack)
            for raw_path in sorted(approved_paths):
                path = relative_path(raw_path, limits)
                with ExitStack() as branch:
                    parent = fd
                    parts = path.split("/")
                    for part in parts[:-1]:
                        parent = _open_directory(parent, part, branch)
                    info = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise ValueError("Unsafe snapshot artifact")
                    total += info.st_size
                    if info.st_size > limits.max_file_bytes or total > limits.max_total_bytes:
                        raise ValueError("Snapshot exceeds configured byte limit")
                    captured[path] = _read_artifact(fd, path, info.st_size, limits.max_file_bytes)
        return captured
    except Exception as exc:
        logger.warning("Native workspace snapshot refused (%s)", type(exc).__name__)
        raise
