"""Stage a minimal bound-runtime install bundle; never mutate live Hermes.

Inputs are the existing exact qualified Penny checkout, disposable probe
directory, and pinned live Hermes checkout. Only Git-tracked Python source
and the three qualified native runtime files are staged, not private data.
"""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile

logger = logging.getLogger(__name__)
PIN = "a6d60eda2aa6d0bf59189a79647ca8e35600a141"
TARGETS = ("gateway/session_kanban.py", "tools/kanban_tools.py",
           "tools/kanban_tools_schemas.py")
PATCHES = ("glassbox-kanban-cwd", "compact-own-card-show", "penny-bound-runtime")
PASS = {"status": "passed", "native_cycles": 2, "defect_rework": True,
        "exact_completion": True, "receipt_reconciliation": True,
        "live_containment": False}


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def digest(raw):
    return sha256(raw).hexdigest()


def regular(root, relative):
    path = root / relative
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Unsafe source path: " + relative)
    return path.read_bytes()


def verify_pass(probe):
    # A successful disposable log is not an owner approval or live evidence.
    raw = regular(probe, "native.log")
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("Unexpected qualification log size")
    rows = []
    for line in raw.splitlines():
        if line.startswith(b'{"status":'):
            rows.append(json.loads(line))
    if len(rows) != 1 or rows[0] != PASS:
        raise ValueError("Exact disposable native qualification result missing")
    return digest(raw)


def choose_live(relative, live, variants, desired):
    if live == desired:
        return "already-staged"
    if live not in variants:
        raise ValueError("Unknown live modification; preserve and reconcile: " + relative)
    return "replace-in-maintenance"


def stage(repo, probe, live, revision, destination):
    try:
        repo, probe, live = (Path(p).resolve(strict=True) for p in (repo, probe, live))
        destination = Path(destination)
        if not destination.is_absolute() or destination.parent.resolve(strict=True) != destination.parent:
            raise ValueError("Noncanonical staging destination")
        if destination.exists() or destination.is_symlink():
            raise ValueError("Staging destination already exists")
        if destination.is_relative_to(live) or destination.is_relative_to(probe):
            raise ValueError("Stage outside runtime and qualification source")
        if git(repo, "rev-parse", revision + "^{commit}").decode().strip() != revision:
            raise ValueError("Exact qualified Penny revision required")
        if git(live, "rev-parse", "HEAD").decode().strip() != PIN:
            raise ValueError("Installed Hermes revision changed")
        evidence = verify_pass(probe)
        source = probe / "source"
        # Reconstruct the known native target variants without importing live
        # modules, running inference, or applying anything to live files.
        with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
            root = Path(folder).resolve()
            native = root / "native"
            native.mkdir()
            with (root / "native.tar").open("wb") as stream:
                subprocess.run(["git", "-C", str(live), "archive", PIN, *TARGETS],
                               check=True, stdout=stream)
            subprocess.run(["tar", "-xf", str(root / "native.tar"), "-C", str(native)],
                           check=True)
            subprocess.run(["git", "init", "-q", str(native)], check=True)
            variants = {p: [regular(native, p)] for p in TARGETS}
            for patch in PATCHES:
                name = f"patches/hermes-a6d60eda-{patch}.patch"
                path = root / (patch + ".patch")
                path.write_bytes(git(repo, "show", revision + ":" + name))
                subprocess.run(["git", "-C", str(native), "apply", "--check",
                                *[f"--include={p}" for p in TARGETS], str(path)], check=True)
                subprocess.run(["git", "-C", str(native), "apply",
                                *[f"--include={p}" for p in TARGETS], str(path)], check=True)
                for p in TARGETS:
                    variants[p].append(regular(native, p))
            desired = {p: regular(native, p) for p in TARGETS}
            rows, contents = [], {}
            for p in TARGETS:
                current = regular(live, p)
                if regular(source, p) != desired[p]:
                    raise ValueError("Qualified native source changed: " + p)
                action = choose_live(p, current, variants[p], desired[p])
                rows.append({"path": p, "before_sha256": digest(current),
                             "after_sha256": digest(desired[p]), "action": action})
                contents[p] = desired[p]
            # The namespace package in the passing probe has no root init.
            # Never overlay another installed Penny package or unknown files.
            if os.path.lexists(live / "penny"):
                raise ValueError("Existing live penny namespace requires reconciliation")
            names = git(repo, "ls-tree", "-r", "--name-only", revision, "--", "penny/qc").decode().splitlines()
            if not names or any(not p.startswith("penny/qc/") or not p.endswith(".py") for p in names):
                raise ValueError("Unexpected qualified package inventory")
            for p in names:
                raw = git(repo, "show", revision + ":" + p)
                if regular(source, p) != raw:
                    raise ValueError("Qualified package changed: " + p)
                contents[p] = raw
                rows.append({"path": p, "before_sha256": None,
                             "after_sha256": digest(raw), "action": "add-in-maintenance"})
            # Publish only a complete private bundle; no live destination writes.
            bundle = root / "bundle"
            bundle.mkdir(mode=0o700)
            for p, raw in contents.items():
                target = bundle / p
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                target.chmod(0o600)
            manifest = {"schema": "penny.bound-install-stage/v1", "penny_revision": revision,
                        "hermes_revision": PIN, "qualification_log_sha256": evidence,
                        "files": rows, "live_mutation": False, "commissioned": False}
            (bundle / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
            (bundle / "manifest.json").chmod(0o600)
            # Refuse overwriting another staging artifact.
            if destination.exists() or destination.is_symlink():
                raise ValueError("Staging destination appeared")
            bundle.rename(destination)
        return manifest
    except Exception:
        logger.exception("Held installation staging stopped; live runtime unchanged")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("repo", "probe", "live", "revision", "destination"):
        parser.add_argument("--" + arg, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    manifest = stage(args.repo, args.probe, args.live, args.revision, args.destination)
    print(json.dumps({"status": "staged", "files": len(manifest["files"]),
                      "live_mutation": False, "commissioned": False}))
