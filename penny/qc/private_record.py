"""Shared private atomic evidence storage; never a scheduler or approval authority."""
import logging
import os
from pathlib import Path
import stat
from uuid import uuid4

from .common import digest

logger = logging.getLogger(__name__)


def open_private_root(root):
    root = Path(root)
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise ValueError("Noncanonical private archive root")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Archive root must be private and service-owned")
        return fd
    except Exception:
        os.close(fd)
        raise


def _read_equal(root_fd, name, expected):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                 dir_fd=root_fd)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1
                or info.st_size != len(expected)
                or stream.read(len(expected) + 1) != expected):
            raise ValueError("Conflicting or unsafe archived submission/receipt")


def persist_private_record(root, key, raw, *, require_new=False):
    """Publish one digest-keyed immutable record without overwriting.

    Exact replay is allowed only for records whose caller explicitly permits
    it. An existing exclusive intent requires native-state reconciliation.
    The deployment must independently protect the root from agent access.
    """
    root_fd = None
    temporary = None
    try:
        digest(key, "private record key")
        if type(raw) is not bytes or type(require_new) is not bool:
            raise ValueError("Invalid private record")
        root_fd = open_private_root(root)
        name = key + ".json"
        temporary = "." + uuid4().hex + ".tmp"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                     os.O_NOFOLLOW, 0o600, dir_fd=root_fd)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, name, src_dir_fd=root_fd, dst_dir_fd=root_fd,
                    follow_symlinks=False)
        except FileExistsError:
            if require_new:
                raise RuntimeError("Existing review intent; reconcile native state")
        os.unlink(temporary, dir_fd=root_fd)
        temporary = None
        _read_equal(root_fd, name, raw)
        os.fsync(root_fd)
        return key
    except Exception as exc:
        logger.warning("Private record refused (%s)", type(exc).__name__)
        raise
    finally:
        if root_fd is not None:
            try:
                if temporary is not None:
                    try:
                        os.unlink(temporary, dir_fd=root_fd)
                    except FileNotFoundError:
                        pass
            finally:
                os.close(root_fd)
