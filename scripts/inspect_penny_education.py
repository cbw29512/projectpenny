"""Owner-only read-only inventory of an existing education bundle.

No agent inference, reference copying, answer-key reads, or permission changes.
The resulting report establishes local filesystem observations only.
"""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import stat

logger = logging.getLogger(__name__)
MAX_ENTRIES = 4000
MAX_MANIFEST_BYTES = 8 * 1024 * 1024
ROLES = ("penny", "qc", "penny-research")


def canonical_dir(path):
    path = Path(path)
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("Explicit canonical existing directory required")
    return path


def file_digest(path, limit):
    # Never follow a symlink or open a device/FIFO. Do not emit file contents.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError("Unsafe or oversized inventory file")
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > limit
                or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError("Inventory file changed during read")
        return sha256(raw).hexdigest()


def refuse_walk_error(error):
    # os.walk otherwise suppresses directory enumeration failures. A partial
    # inventory cannot be presented as a complete physical inventory.
    logger.error("Education directory enumeration failed (%s; errno=%s)",
                 type(error).__name__, error.errno)
    raise error


def inventory(bundle, profiles=()):
    """Schema v1: physical inventory and role identity digests, no access claim."""
    try:
        root = canonical_dir(bundle)
        groups, manifests, links = {}, [], 0
        visited = 0
        for directory, dirs, files in os.walk(root, followlinks=False, onerror=refuse_walk_error):
            folder = Path(directory)
            dirs.sort()
            files.sort()
            visited += len(dirs) + len(files)
            if visited > MAX_ENTRIES:
                raise ValueError("Education inventory exceeds bounded entry count")
            for name in list(dirs):
                if (folder / name).is_symlink():
                    dirs.remove(name)
                    links += 1
                elif name in (".git", ".venv", "__pycache__", "node_modules"):
                    dirs.remove(name)
            for name in files:
                item = folder / name
                if item.is_symlink():
                    links += 1
                    continue
                if not stat.S_ISREG(item.lstat().st_mode):
                    continue
                rel = item.relative_to(root)
                group = rel.parts[0] if len(rel.parts) > 1 else "(root)"
                groups[group] = groups.get(group, 0) + 1
                # Only explicitly named manifest metadata; never open curriculum
                # answers, questions, lessons, credentials, or arbitrary JSON.
                if name == "manifest.json":
                    manifests.append({"path": rel.as_posix(),
                                      "sha256": file_digest(item, MAX_MANIFEST_BYTES)})
        profiles_found = []
        for supplied in profiles:
            profile = canonical_dir(supplied)
            if profile.name not in ROLES or any(r["role"] == profile.name for r in profiles_found):
                raise ValueError("Unsupported or duplicate profile")
            if profile.is_relative_to(root) or root.is_relative_to(profile):
                raise ValueError("Education bundle and live profile overlap")
            soul = profile / "SOUL.md"
            profiles_found.append({"role": profile.name, "path": str(profile),
                                   "soul_sha256": file_digest(soul, 80000)})
        return {"schema": "penny.education-inventory/v1", "bundle": str(root),
                "groups": dict(sorted(groups.items())),
                "manifests": sorted(manifests, key=lambda row: row["path"]),
                "symlinks_skipped": links, "profiles": profiles_found,
                "agent_access_verified": False, "learning_reuse_verified": False,
                "production_authorized": False}
    except Exception as exc:
        logger.warning("Education inventory refused (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--profile", action="append", default=[], type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(inventory(args.bundle, args.profile), indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Education inventory stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
