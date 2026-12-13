"""Reconcile existing QC files without touching the live runtime."""
from hashlib import sha256
import logging
import os
from pathlib import Path
import subprocess

logger = logging.getLogger(__name__)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def private_source(root, relative):
    path = root / relative
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Unsafe existing source: " + relative)
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("Oversized existing source: " + relative)
    return path.read_bytes()


def validate_namespace(live, names):
    """Preserve other Penny departments; reject unqualified QC import paths."""
    try:
        for relative in ("penny", "penny/qc", "penny/runtime"):
            path = live / relative
            if os.path.lexists(path):
                if path.resolve(strict=True) != path or not path.is_dir():
                    raise ValueError("Unsafe existing package directory: " + relative)
        root_init = live / "penny/__init__.py"
        if os.path.lexists(root_init) and private_source(live, "penny/__init__.py").strip():
            # The qualified root is a namespace package. Do not execute an
            # unknown initializer before importing the trusted QC adapter.
            raise ValueError("Nonempty live Penny initializer requires reconciliation")
        if any(p.startswith("penny/runtime/") for p in names):
            runtime_init = live / "penny/runtime/__init__.py"
            if os.path.lexists(runtime_init) and private_source(live, "penny/runtime/__init__.py").strip():
                raise ValueError("Nonempty live runtime initializer requires reconciliation")
        qc = live / "penny/qc"
        if qc.is_dir():
            expected = set(names)
            for item in qc.iterdir():
                relative = item.relative_to(live).as_posix()
                if item.name == "__pycache__":
                    if item.is_symlink() or not item.is_dir():
                        raise ValueError("Unsafe live QC bytecode cache")
                    # Do not copy or delete caches during read-only staging.
                    continue
                if relative not in expected:
                    raise ValueError("Unqualified live QC entry; preserve: " + relative)
    except Exception:
        logger.exception("Live namespace validation stopped")
        raise


def package_row(repo, live, revision, relative, desired):
    """Accept only missing, identical or exact same-path ancestor bytes.

    A matching blob at some unrelated path or commit is not provenance.
    Local differences are never implicitly approved by this preparation.
    """
    try:
        path = live / relative
        row = {"path": relative, "before_sha256": None,
               "after_sha256": sha256(desired).hexdigest(),
               "action": "add-in-maintenance"}
        if not os.path.lexists(path):
            return row
        current = private_source(live, relative)
        row["before_sha256"] = sha256(current).hexdigest()
        if current == desired:
            row["action"] = "already-staged"
            return row
        if git(repo, "rev-parse", "--is-shallow-repository").strip() != b"false":
            raise ValueError("Fetch qualified ancestry before reconciling: " + relative)
        history = git(repo, "log", "--full-history", "--format=%H",
                      "--max-count=256", revision, "--", relative).decode().splitlines()
        for ancestor in history:
            # A path-deletion commit has no blob. ls-tree distinguishes that
            # case from an inability to read a known object.
            if not git(repo, "ls-tree", ancestor, "--", relative).strip():
                continue
            if git(repo, "show", ancestor + ":" + relative) == current:
                row.update(action="replace-in-maintenance", previous_revision=ancestor)
                return row
        raise ValueError("Unknown live QC modification; preserve and reconcile: " + relative)
    except Exception:
        logger.exception("Existing QC source reconciliation stopped")
        raise
