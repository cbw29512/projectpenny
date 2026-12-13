"""Owner-side held installation file transaction; no task or service changes."""
from hashlib import sha256
import logging
import os
from pathlib import Path
import stat
import tempfile

logger = logging.getLogger(__name__)


def read_path(root, name):
    path = root / name
    if path.resolve() != path:
        raise ValueError("Unsafe install path: " + name)
    if not os.path.lexists(path):
        return None
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Unsafe install file: " + name)
    return path.read_bytes()


def digest(raw):
    return None if raw is None else sha256(raw).hexdigest()


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_atomic(target, raw, mode):
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target.resolve() != target:
        raise ValueError("Unsafe install target")
    fd, name = tempfile.mkstemp(prefix=".penny-install-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            os.fchmod(stream.fileno(), mode)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, target)
        sync_dir(target.parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def plan_files(live, bundle, rows):
    """Recheck all paths and exact staged/before bytes before any mutation."""
    try:
        plan = []
        for row in rows:
            name = row["path"]
            desired = read_path(bundle, name)
            current = read_path(live, name)
            if desired is None or digest(desired) != row["after_sha256"]:
                raise ValueError("Staged bytes changed: " + name)
            if digest(current) not in (row["before_sha256"], row["after_sha256"]):
                raise ValueError("Live bytes changed since staging: " + name)
            compile(desired, name, "exec")
            mode = stat.S_IMODE((live / name).stat().st_mode) if current is not None else 0o600
            plan.append((name, current, desired, mode))
        if any(current != desired for _, current, desired, _ in plan):
            for row, (_, current, _, _) in zip(rows, plan):
                if digest(current) != row["before_sha256"]:
                    raise ValueError("Partial prior installation requires reconciliation")
        return plan
    except Exception:
        logger.exception("Install file plan refused")
        raise


def install_files(live, plan, backup):
    """Caller must keep every gateway/worker stopped throughout this call."""
    changed = []
    try:
        for name, current, _, mode in plan:
            if current is not None:
                write_atomic(backup / "original" / name, current, mode)
        sync_dir(backup)
        # Backups precede all replacement; preserve them after success or error.
        for name, current, desired, mode in plan:
            if read_path(live, name) != current:
                raise ValueError("Live file changed during maintenance: " + name)
            if current != desired:
                changed.append((name, current, mode))
                write_atomic(live / name, desired, mode)
        for name, _, desired, _ in plan:
            if read_path(live, name) != desired:
                raise ValueError("Installed file verification failed: " + name)
        # Invalidate only bytecode caches of the explicitly selected modules.
        # Keep all unrelated cached/source files. Python may regenerate these.
        for name, _, _, _ in plan:
            target = live / name
            cache = target.parent / "__pycache__"
            if cache.exists() or cache.is_symlink():
                if cache.is_symlink() or not cache.is_dir():
                    raise ValueError("Unsafe bytecode cache directory")
                for item in cache.glob(target.stem + ".*.pyc"):
                    if item.is_symlink() or not item.is_file():
                        raise ValueError("Unsafe selected bytecode cache")
                    item.unlink()
                sync_dir(cache)
        return changed
    except Exception:
        logger.exception("Held installation failed; restoring modified source")
        restore_files(live, changed)
        raise


def restore_files(live, changed):
    try:
        for name, original, mode in reversed(changed):
            target = live / name
            if original is None:
                target.unlink(missing_ok=True)
                sync_dir(target.parent)
            else:
                write_atomic(target, original, mode)
    except Exception:
        logger.exception("Rollback incomplete; keep gateway stopped")
        raise
