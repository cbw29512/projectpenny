"""Small, shared durable-state primitives for the POSIX Penny services."""
import fcntl
import hashlib
import json
import logging
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

LOG = logging.getLogger(__name__)


def atomic_json(path, record, indent=2):
    """Publish a complete private JSON document without shared temp-file races."""
    target = Path(path)
    temp = None
    try:
        if target.is_symlink():
            raise ValueError("Refusing symlink state file")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         prefix=".state-", delete=False) as stream:
            temp = Path(stream.name)
            json.dump(record, stream, indent=indent, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, target)
    except (OSError, ValueError, TypeError):
        LOG.exception("Cannot commit state file %s", target.name)
        raise
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def load_json_object(path, limit=65536):
    """Bound the actual read, reject non-object JSON and avoid metadata symlinks."""
    try:
        path = Path(path)
        if path.is_symlink():
            raise ValueError("Refusing symlink state file")
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("State document exceeds size limit")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("State document must be a JSON object")
        return value
    except (OSError, ValueError, TypeError):
        LOG.warning("Cannot load state document %s", Path(path).name)
        raise


def file_digest(path):
    """One shared streaming SHA-256 implementation; bounded memory for large videos."""
    try:
        digest = hashlib.sha256()
        with Path(path).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        LOG.exception("Cannot hash file %s", Path(path).name)
        raise


@contextmanager
def package_lock(root, name=".owner-decision.lock"):
    """Serialize state mutations across HTTP threads and separate POSIX processes."""
    root = Path(root).resolve(strict=True)
    path = root / name
    flags = os.O_CREAT | os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW
    try:
        fd = os.open(path, flags, 0o600)
        with os.fdopen(fd, "a") as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
    except OSError:
        LOG.exception("Unable to lock package state %s", root.name)
        raise

def worker_environment():
    """Hermes does not need the separate browser owner's credential."""
    return {key: value for key, value in os.environ.items() if key != "PENNY_REVIEW_TOKEN"}
