#!/usr/bin/env python3
"""Reconcile only the existing inactive, disabled QC installation to a pinned pass."""
import argparse
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

from qc_held_delta import (read_file, checked_delta, atomic_write, apply_delta,
                           protected_dir, verify_candidate)

APP = Path("/opt/penny/qc")
ETC = Path("/etc/penny-qc")
UNIT = Path("/etc/systemd/system/penny-qc-proxy.service")
MANIFEST = Path(__file__).with_name("qc_held_delta_manifest.json")


def command(*args):
    return subprocess.check_output(args, text=True, timeout=30).strip()


def held():
    """No manager changes; the maintenance window excludes concurrent operators."""
    expected = {"FragmentPath": str(UNIT), "DropInPaths": "",
                "ActiveState": "inactive", "UnitFileState": "disabled", "MainPID": "0"}
    for key, value in expected.items():
        if command("systemctl", "show", UNIT.name, "-p", key, "--value") != value:
            raise ValueError("QC unit not held: " + key)
    if command("ss", "-H", "-ltn", "sport = :18883"):
        raise ValueError("QC port is occupied")
    for name in ("activation.json", "semantic-report.jsonl"):
        if os.path.lexists(ETC / name):
            raise ValueError("Production credentials already provisioned")


def reconcile(args, manifest):
    root = args.candidate.resolve(strict=True)
    # Do not execute Git in a user-owned checkout as root. The entire
    # candidate byte inventory is pinned by checked_delta below.
    held()
    paths = {key: APP/"app"/key for key in manifest["after"] if key.endswith(".py")}
    paths["deployment/qc/penny-qc-proxy.service"] = APP/"units/held.service"
    paths["deployment/qc/penny-qc-proxy-production.service"] = APP/"units/production.service"
    module_root = APP/"app/penny/qc"
    if {p.name for p in module_root.iterdir()} != {p.name for p in paths.values() if p.suffix == ".py"}:
        raise ValueError("Unexpected installed module inventory")
    if {p.name for p in (APP/"app").iterdir()} != {"penny"} or {p.name for p in (APP/"app/penny").iterdir()} != {"qc"}:
        raise ValueError("Unexpected installed import tree")
    for path in (*paths.values(), UNIT, ETC/"proxy.json"):
        if stat.S_IMODE(path.lstat().st_mode) != 0o644:
            raise ValueError("Unexpected installed file mode: " + str(path))
    old = {key: read_file(path, root=True) for key, path in paths.items()}
    new = {key: read_file(root/key) for key in paths}
    delta = checked_delta(old, new, manifest["before"], manifest["after"])
    if read_file(UNIT, root=True) != new["deployment/qc/penny-qc-proxy.service"]:
        raise ValueError("Installed unit differs from qualified held template")
    token = read_file(ETC/"token", root=True, private=True, limit=257)
    config = read_file(args.config, private=True, limit=16384)
    report = read_file(args.report, private=True)
    if hashlib.sha256(report).hexdigest() != manifest["report_sha256"]:
        raise ValueError("Wrong exact report")
    existing = read_file(ETC/"proxy.json", root=True, limit=16384)
    previous = json.loads(existing)
    desired = json.loads(config)
    # Only the measured reasoning/sampling settings may change.
    if args.indexed_report:
        if existing != config:
            raise ValueError("Indexed repair must preserve exact installed settings")
        private = read_file(args.indexed_report, private=True, limit=2*1024*1024)
        if hashlib.sha256(private).hexdigest() != manifest["private_report_sha256"]:
            raise ValueError("Wrong verified private report")
        modules = {Path(key).name: hashlib.sha256(raw).hexdigest()
                   for key,raw in new.items() if key.endswith(".py")}
        fingerprint = hashlib.sha256(json.dumps(modules,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
        if fingerprint != manifest["runtime_sha256"]:
            raise ValueError("Candidate differs from target-tested runtime")
    elif existing != config:
        if previous["adapter"].get("think") != "medium" or previous["adapter"].get("temperature", 0) != 0:
            raise ValueError("Unknown prior configuration")
        previous["adapter"].update(think="high", temperature=0.2)
        if previous != desired or not delta:
            raise ValueError("Unexpected configuration or interrupted update")
    elif delta:
        raise ValueError("Candidate configuration with predecessor modules; reconcile manually")
    with tempfile.TemporaryDirectory(prefix=".qc-verify-", dir=APP) as temp:
        folder = Path(temp)
        for key, raw in new.items():
            path = folder/key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        (folder/"proxy.json").write_bytes(config)
        (folder/"semantic-report.jsonl").write_bytes(report)
        verify_candidate(folder, manifest["report_sha256"], ETC/"token")
    changes = {paths[key]: raw for key, raw in delta.items()}
    if existing != config:
        changes[ETC/"proxy.json"] = config
    print(json.dumps({"status": "verified-plan", "changed": [str(p) for p in changes],
                      "production_authorized": False}), flush=True)
    if not args.apply or not changes:
        return
    # Retain the exact previously validated bytes, not a fresh unknown snapshot.
    originals = {paths[key]: old[key] for key in delta}
    if existing != config:
        originals[ETC/"proxy.json"] = existing
    if any(read_file(path, root=True) != raw for path, raw in originals.items()):
        raise ValueError("QC targets changed after preflight")
    backup = Path(tempfile.mkdtemp(prefix=".held-backup-", dir=APP))
    for path, raw in originals.items():
        atomic_write(backup/path.name, raw, 0o600)
    print("Original bytes retained in " + str(backup), flush=True)
    def verify():
        held()
        if read_file(UNIT, root=True) != new["deployment/qc/penny-qc-proxy.service"]:
            raise ValueError("Held unit changed during reconciliation")
        for key, path in paths.items():
            if read_file(path, root=True) != new[key]:
                raise ValueError("Installed candidate mismatch")
        if read_file(ETC/"proxy.json", root=True) != config or read_file(ETC/"token", root=True, private=True) != token:
            raise ValueError("Configuration or token mismatch")
    held()
    apply_delta(changes, originals, verify=verify)
    print("HELD QC RECONCILED — inactive, disabled, no production authority.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("candidate", "config", "report"):
        parser.add_argument("--"+name, required=True, type=Path)
    parser.add_argument("--indexed-report", type=Path,
                        help="Exact verified private report for indexed repair")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        if sys.platform != "linux" or os.getuid() != 0:
            raise ValueError("Root Linux maintenance required")
        os.umask(0o077)
        for path in (Path("/"), Path("/opt"), APP.parent, APP, APP/"app",
                     APP/"app/penny", APP/"app/penny/qc", APP/"units", ETC,
                     Path("/etc"), UNIT.parent.parent, UNIT.parent):
            protected_dir(path)
        fd = os.open(ETC/".provision.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        with os.fdopen(fd, "rb+") as lock:
            info = os.fstat(lock.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600:
                raise ValueError("Unsafe QC maintenance lock")
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            manifest = MANIFEST.with_name("qc_indexed_delta_manifest.json") if args.indexed_report else MANIFEST
            reconcile(args, json.loads(manifest.read_text()))
        return 0
    except Exception:
        logging.exception("Held QC reconciliation stopped")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
