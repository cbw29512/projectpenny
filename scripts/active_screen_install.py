"""Guarded owner-owned file replacement and recovery for the active screen."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import stat
import tempfile

from stage_active_command_center import ORIGINALS

logger = logging.getLogger(__name__)


def write(path, raw, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".screen-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), mode)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def checked(root, name):
    path = root/name
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError("Unsafe screen path")
    if path.exists() and (not path.is_file() or path.stat().st_uid != os.getuid()):
        raise ValueError("Unexpected screen ownership/type")
    return path


def manifest(work):
    names = json.loads((work/"files.json").read_text())
    if type(names) is not list or not names or len(set(names)) != len(names):
        raise ValueError("Invalid stage inventory")
    return names


def restore(root, work):
    records = json.loads((work/"backup.json").read_text())
    failures = []
    for name, row in records.items():
        try:
            target = checked(root, name)
            staged = (work/"stage"/name).read_bytes()
            previous = (work/"backup"/name).read_bytes() if row is not None else None
            current = target.read_bytes() if target.exists() else None
            if current == previous:
                continue
            if current != staged:
                raise ValueError("Foreign bytes encountered")
            if row is None:
                target.unlink()
            else:
                write(target, previous, row)
        except Exception:
            logger.exception("Screen restore requires manual recovery: %s", name)
            failures.append(name)
    if failures:
        raise RuntimeError("Incomplete restoration")


def install(root, work, *, originals=None):
    originals = ORIGINALS if originals is None else originals
    records = {}
    names = manifest(work)
    for name in names:
        target = checked(root, name)
        if name in originals:
            raw = target.read_bytes()
            if sha256(raw).hexdigest() != originals[name]:
                raise ValueError("Live predecessor changed: " + name)
            records[name] = stat.S_IMODE(target.stat().st_mode)
            write(work/"backup"/name, raw, 0o600)
        else:
            if os.path.lexists(target):
                raise ValueError("Unexpected preexisting extension: " + name)
            records[name] = None
    write(work/"backup.json", json.dumps(records).encode(), 0o600)
    try:
        for name, mode in records.items():
            target = checked(root, name)
            old = (work/"backup"/name).read_bytes() if mode is not None else None
            if (target.read_bytes() if target.exists() else None) != old:
                raise ValueError("Live source changed")
            write(target, (work/"stage"/name).read_bytes(), mode or 0o600)
    except Exception:
        logger.exception("Screen update failed")
        restore(root, work)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("install", "restore"))
    parser.add_argument("root", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        (install if args.mode == "install" else restore)(root, args.work.resolve(strict=True))
        return 0
    except Exception as exc:
        logger.error("Screen installation refused (%s): %s", type(exc).__name__, exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
