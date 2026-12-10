"""One MacBook native business-worker slot; Hermes retains dispatch authority."""
from contextlib import contextmanager
import fcntl
import logging
import os
from pathlib import Path
import stat

from .private_record import open_private_root

logger = logging.getLogger(__name__)
ROLES = frozenset(("penny", "qc"))
LOCK_NAME = "macbook-resource.lock"


class MacBookSlotBusy(RuntimeError):
    """Unexpected contention after native dispatch; no model turn may start."""


def is_macbook_role(profile):
    return profile in ROLES


@contextmanager
def _slot(*, root=None, create):
    # Both profiles use the same protected service-account root. The lock is
    # never unlinked: replacing a locked inode could admit a second worker.
    root = Path.home() / ".penny-native" if root is None else Path(root)
    directory = None
    fd = None
    try:
        directory = open_private_root(root)
        flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
        if create:
            flags |= os.O_CREAT
        try:
            fd = os.open(LOCK_NAME, flags, 0o600, dir_fd=directory)
        except FileNotFoundError:
            if create:
                raise
            # An absent lock is available; a dry-run never creates it.
            yield True
            return
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise ValueError("Unsafe MacBook admission lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        current = os.stat(LOCK_NAME, dir_fd=directory, follow_symlinks=False)
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            raise ValueError("MacBook admission lock replaced")
        yield True
    finally:
        if fd is not None:
            os.close(fd)
        if directory is not None:
            os.close(directory)


@contextmanager
def worker_slot(profile, *, root=None):
    """Hold through the entire native turn, including retries and review."""
    try:
        if not is_macbook_role(profile):
            yield
            return
        with _slot(root=root, create=True) as available:
            if not available:
                raise MacBookSlotBusy("MacBook native worker slot already held")
            logger.info("MacBook native worker slot acquired (%s)", profile)
            yield
    except Exception as exc:
        logger.warning("MacBook native worker stopped (%s)", type(exc).__name__)
        raise


class DispatchAdmission:
    """Per-tick shared capacity, derived from the existing native DB.

    Hermes' board single-writer lock serializes normal claim creation. Count
    current claims (including workers not yet started); the OS lock catches
    the tail of a worker whose card has already moved out of running.
    """

    def __init__(self, conn, *, root=None):
        self.root = root
        self.running = conn.execute(
            "SELECT count(*) FROM tasks WHERE status='running' "
            "AND assignee IN (?,?)", tuple(sorted(ROLES))).fetchone()[0]
        self.review_reserved = False

    def deferred(self, profile, lane):
        if not is_macbook_role(profile):
            return False
        if self.running or (lane == "ready" and self.review_reserved):
            return True
        try:
            with _slot(root=self.root, create=False) as available:
                return not available
        except Exception as exc:
            # Unsafe or missing protected storage is not a free resource.
            # Leave local work unclaimed; unrelated roles can still proceed.
            logger.warning("MacBook native admission unavailable (%s)", type(exc).__name__)
            return True

    def spawned(self, profile):
        if is_macbook_role(profile):
            self.running += 1
