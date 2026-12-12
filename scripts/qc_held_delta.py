"""Bounded regular files and atomic, recoverable held-runtime changes."""
import hashlib
import logging
import os
from pathlib import Path
import stat
import subprocess
import tempfile

logger = logging.getLogger(__name__)


def read_file(path, *, limit=1024*1024, root=False, private=False):
    """Never follow a final symlink, pipe or device; reject changing files."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_size > limit
                or (root and (info.st_uid != 0 or info.st_mode & 0o022))
                or (private and stat.S_IMODE(info.st_mode) != 0o600)):
            raise ValueError("Unsafe QC input file: " + str(path))
        raw = stream.read(limit+1)
        end = os.fstat(stream.fileno())
        if (len(raw) > limit or (info.st_size, info.st_mtime_ns, info.st_ctime_ns) !=
                (end.st_size, end.st_mtime_ns, end.st_ctime_ns)):
            raise ValueError("QC input changed: " + str(path))
        return raw


def blob(raw):
    # Git object identity, not a substitute for the separately pinned report SHA-256.
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw,
                        usedforsecurity=False).hexdigest()


def checked_delta(installed, candidate, before, after):
    """Require complete exact predecessor or candidate, never a mixed tree."""
    if not set(installed) == set(candidate) == set(before) == set(after):
        raise ValueError("QC runtime inventory mismatch")
    if any(blob(candidate[key]) != after[key] for key in after):
        raise ValueError("Candidate source differs from qualified revision")
    actual = {key: blob(raw) for key, raw in installed.items()}
    if actual == after:
        return {}
    if actual != before:
        raise ValueError("Unknown or partial installed QC revision")
    return {key: candidate[key] for key in after if before[key] != after[key]}


def atomic_write(path, raw, mode):
    """Replace one file in its own filesystem; never truncate live bytes."""
    path = Path(path)
    fd, temporary = tempfile.mkstemp(prefix=".qc-delta-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)


def apply_delta(changes, originals, *, verify):
    """Rollback ordinary exceptions; retain durable original backup on interruption."""
    touched = []
    try:
        for path, raw in changes.items():
            if read_file(path) != originals[path]:
                raise ValueError("QC target changed before replacement")
            touched.append(path)
            atomic_write(path, raw, 0o644)
        verify()
    except Exception:
        logger.exception("Held QC update failed; restoring original bytes")
        for path in reversed(touched):
            try:
                current = read_file(path)
                if current not in (originals[path], changes[path]):
                    raise ValueError("Foreign bytes; manual recovery required")
                if current != originals[path]:
                    atomic_write(path, originals[path], 0o644)
            except Exception:
                logger.exception("Manual recovery required: %s", path)
                # Continue restoring other known files, never overwrite foreign bytes.
        raise


def protected_dir(path):
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
            or info.st_mode & 0o022 or not info.st_mode & 0o001):
        raise ValueError("Unsafe QC directory: " + str(path))


def verify_candidate(folder, expected_hash, token_path):
    """Use the frozen, copied runtime to recompute the exact passing report."""
    code = """import sys
sys.path.insert(0, sys.argv[1])
from penny.qc.proxy_main import load_settings
from penny.qc.semantic_report import verify_report
from penny.qc.semantic_exam_suites import SUITES
port, protocol, _ = load_settings(sys.argv[2], sys.argv[3], inspection_enabled=False)
cfg = protocol.state.adapter.config
if (port != 18883 or cfg.model != "gpt-oss:20b" or cfg.think != "high"
        or cfg.temperature != 0.2 or cfg.context != 8192 or cfg.max_output_tokens != 4096):
    raise ValueError("Unexpected frozen candidate")
result = verify_report(sys.argv[4], cfg, suite=SUITES[1])
if result["report_sha256"] != sys.argv[5]:
    raise ValueError("Unexpected qualification report")
"""
    subprocess.run(["/usr/bin/python3", "-I", "-B", "-c", code, str(folder),
                    str(folder/"proxy.json"), str(token_path),
                    str(folder/"semantic-report.jsonl"), expected_hash],
                   check=True, timeout=60)
