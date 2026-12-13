"""Prepare exact verified files in a protected local Good root.

Only the trusted finalizer may call this after the complete independent gate.
A directory is not acceptance; the native completion receipt is authoritative.
"""
import fcntl
import logging
import os
from pathlib import Path
import shutil
import stat
from tempfile import mkdtemp

from .bundle import verify_artifact_bytes
from .common import canonical_sha256
from .private_record import open_private_root
from .request import validate_review_request
from .workspace_capture import capture_artifacts

logger = logging.getLogger(__name__)


def _verify_tree(root, request, paths, *, limits, now):
    # Check the complete inventory, including extra directories and symlinks.
    expected_dirs = {str(parent) for path in paths
                     for parent in Path(path).parents if str(parent) != "."}
    files, dirs = set(), set()
    def refuse_walk_error(exc):
        # os.walk otherwise silently skips unreadable directories.
        raise exc

    for folder, children, names in os.walk(root, followlinks=False,
                                           onerror=refuse_walk_error):
        for name in children + names:
            item = Path(folder) / name
            info = item.lstat()
            if (info.st_uid != os.getuid() or info.st_mode & 0o077
                    or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode))):
                raise ValueError("Unsafe Good tree entry")
            rel = str(item.relative_to(root))
            # Stop immediately on unexpected entries rather than collecting
            # or descending through a potentially unbounded foreign tree.
            if stat.S_ISDIR(info.st_mode):
                if rel not in expected_dirs:
                    raise ValueError("Good tree inventory differs from manifest")
                dirs.add(rel)
            else:
                if rel not in paths:
                    raise ValueError("Good tree inventory differs from manifest")
                files.add(rel)
    if files != set(paths) or dirs != expected_dirs:
        raise ValueError("Good tree inventory differs from manifest")
    capture_artifacts(request, approved_workspace=str(root),
                      approved_paths=paths, limits=limits, now=now)


def verify_prepared_good(root, request, *, limits, now):
    """Read-only verification of the complete, protected existing Good tree.

    Never create missing Good bytes during receipt recovery. Both finalization
    and recovery use the same exact inventory and content verification as
    preparation. The deployment must still enforce protected ancestors and
    the existing single-writer protocol.
    """
    root_fd = target_fd = None
    try:
        validate_review_request(request, limits=limits, now=now)
        root = Path(root)
        root_fd = open_private_root(root)
        target = root / canonical_sha256(request)
        target_fd = open_private_root(target)
        paths = frozenset(row["relative_path"] for row in request["artifacts"])
        _verify_tree(target, request, paths, limits=limits, now=now)
        return str(target)
    except Exception as exc:
        logger.warning("Prepared Good verification refused (%s)", type(exc).__name__)
        raise
    finally:
        if target_fd is not None:
            os.close(target_fd)
        if root_fd is not None:
            os.close(root_fd)


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def prepare_good(root, request, artifacts, *, limits, now):
    """Publish one complete directory under a trusted single-writer protocol.

    All service writers must honor the root lock. Neither agent can write
    the root or its ancestors. A native failure can leave prepared bytes:
    consumers must use Hermes acceptance, not directory presence.
    """
    root_fd = lock_fd = None
    stage = None
    try:
        verified = verify_artifact_bytes(request, dict(artifacts), limits=limits, now=now)
        root = Path(root)
        root_fd = open_private_root(root)
        lock_fd = os.open(".promotion.lock", os.O_CREAT | os.O_RDWR |
                          os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=root_fd)
        info = os.fstat(lock_fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise ValueError("Unsafe Good promotion lock")
        # No indefinite blocking or retry when another promotion is active.
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        target = root / canonical_sha256(request)
        paths = frozenset(verified)
        if os.path.lexists(target):
            info = target.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError("Unsafe existing Good directory")
            _verify_tree(target, request, paths, limits=limits, now=now)
            os.fsync(root_fd)
            return str(target)
        stage = Path(mkdtemp(prefix=".pending-", dir=root))
        for path, data in verified.items():
            item = stage / path
            # Create private parents from the validated path, never an agent path.
            current = stage
            for part in item.parent.relative_to(stage).parts:
                current = current / part
                current.mkdir(mode=0o700, exist_ok=True)
            fd = os.open(item, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        _verify_tree(stage, request, paths, limits=limits, now=now)
        for folder, _, _ in os.walk(stage, topdown=False):
            _sync_directory(folder)
        # All trusted writers share this lock; refuse any preexisting destination.
        if os.path.lexists(target):
            raise ValueError("Good destination appeared during preparation")
        os.rename(stage, target)
        stage = None
        os.fsync(root_fd)
        return str(target)
    except Exception as exc:
        logger.warning("Good preparation refused (%s)", type(exc).__name__)
        raise
    finally:
        try:
            if stage is not None:
                shutil.rmtree(stage)
        finally:
            if lock_fd is not None:
                os.close(lock_fd)
            if root_fd is not None:
                os.close(root_fd)
