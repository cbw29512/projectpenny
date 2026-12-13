"""One-request Linux Research endpoint for a separately restricted SSH account.

No installer, listener, scheduler or authority to access the business board.
The deployment must protect the code, settings, identity and state directory.
"""
import argparse
from contextlib import contextmanager
import fcntl
import logging
import os
from pathlib import Path
import signal
import stat
import sys

from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import exact_object
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import open_private_root
from penny.runtime.research_inference import ResearchInference
from penny.runtime.research_target import serve_once
from penny.runtime.research_capture import parse_allowlist

logger = logging.getLogger(__name__)


def load_protected_json(value):
    """Require a root-owned nonwritable configuration and ancestry."""
    path = Path(value)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("Noncanonical Research configuration")
    for parent in path.parents:
        info = parent.stat()
        if info.st_uid != 0 or info.st_mode & 0o022 or not stat.S_ISDIR(info.st_mode):
            raise ValueError("Research configuration ancestry is not protected")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022 or info.st_nlink != 1):
            raise ValueError("Research configuration is not protected")
        raw = stream.read(16385)
    if not 0 < len(raw) <= 16384:
        raise ValueError("Research configuration exceeds limit")
    return strict_json(raw)


def load_config(value):
    return AdapterConfig(**exact_object(load_protected_json(value),
                                        AdapterConfig.__dataclass_fields__, "Research model"))


@contextmanager
def admission(root):
    """Serialize endpoint processes; this does not lock unrelated Ollama clients."""
    directory = open_private_root(root)
    fd = None
    try:
        fd = os.open("research.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW |
                     os.O_NONBLOCK, 0o600, dir_fd=directory)
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise ValueError("Unsafe Research admission file")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        if fd is not None:
            os.close(fd)
        os.close(directory)


@contextmanager
def deadline(seconds):
    def expired(signum, frame):
        raise TimeoutError("Research target deadline exceeded")
    previous = signal.signal(signal.SIGALRM, expired)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--sources", help="Protected exact public source allowlist")
    args = parser.parse_args()
    try:
        if sys.platform != "linux" or os.getuid() == 0:
            raise ValueError("Unprivileged Linux Research endpoint required")
        os.umask(0o077)
        # Read the protected configuration only inside admission. An operator
        # may reconcile model residency and configuration under the same lock.
        # The fixed command supplies paths; request bytes cannot choose them.
        with admission(args.state):
            config = load_config(args.config)
            allowed = parse_allowlist(load_protected_json(args.sources)) if args.sources else None
            with deadline(config.timeout_seconds+10):
                serve_once(ResearchInference(config), sys.stdin.buffer, sys.stdout.buffer,
                           allowed_sources=allowed)
        return 0
    except Exception as exc:
        logger.error("Research endpoint stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
