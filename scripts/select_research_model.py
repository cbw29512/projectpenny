"""Reconcile only the installed qualification endpoint; never release tasks."""
from contextlib import contextmanager
import fcntl
from hashlib import sha1
import logging
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys
from tempfile import mkdtemp, mkstemp

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path("/opt/penny-research-link")
STATE = Path("/var/lib/penny-research-link")
ACCOUNT = "penny-research-link"
MODEL = Path("model.json")
ENTRY = Path("penny/runtime/research_entrypoint.py")
# Exact installed predecessor and qualified replacement Git blob identities.
OLD = {MODEL: "ef42b81ae945be07e9bfe459d984d385876d62a8",
       ENTRY: "49e0a2843e1e01cb7fd3121d91c1efe3e80414eb"}
NEW = {MODEL: "32a7432b2a0f69bcc0016b2846cf619bc4cd1c73",
       ENTRY: "a742baff3f6a8d6996487fe881cf9e7cbc1acc7d"}
logger = logging.getLogger(__name__)


def blob(raw):
    return sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()


def protected_bytes(path):
    if path.resolve(strict=True) != path:
        raise ValueError("Noncanonical installed endpoint path")
    for parent in path.parents:
        info = parent.stat()
        if info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError("Unprotected endpoint ancestry")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022 or info.st_nlink != 1):
            raise ValueError("Unprotected endpoint file")
        raw = stream.read(65537)
        if not 0 < len(raw) <= 65536:
            raise ValueError("Endpoint file exceeds bound")
        return raw


@contextmanager
def maintenance_slot():
    uid = pwd.getpwnam(ACCOUNT).pw_uid
    if STATE.resolve(strict=True) != STATE:
        raise ValueError("Noncanonical Research state")
    directory = os.open(STATE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    fd = None
    try:
        info = os.fstat(directory)
        if info.st_uid != uid or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("Unexpected Research state permissions")
        fd = os.open("research.lock", os.O_RDONLY | os.O_NOFOLLOW |
                     os.O_NONBLOCK, dir_fd=directory)
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid or
                stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
            raise ValueError("Unexpected Research lock identity")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        if fd is not None:
            os.close(fd)
        os.close(directory)


def atomic_install(path, raw):
    fd, name = mkstemp(prefix=".research-selection.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o644)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        if protected_bytes(path) != raw:
            raise ValueError("Installed bytes differ")
    finally:
        Path(name).unlink(missing_ok=True)


def residency(mode):
    command = ["/usr/bin/sudo", "-u", ACCOUNT, "/usr/bin/python3", "-I", "-B",
               str(ROOT/"scripts/select_research_residency.py"),
               "--previous", str(ROOT/"previous-model.json"),
               "--selected", str(ROOT/"deployment/research/model.json")]
    if mode:
        command.append(mode)
    subprocess.run(command, check=True, timeout=900)


def reconcile():
    """No configuration change outside the existing exclusive admission slot."""
    new = {MODEL: (ROOT/"deployment/research/model.json").read_bytes(),
           ENTRY: (ROOT/ENTRY).read_bytes()}
    if {p:blob(raw) for p,raw in new.items()} != NEW:
        raise ValueError("Staged replacement bytes differ")
    if blob((ROOT/"previous-model.json").read_bytes()) != OLD[MODEL]:
        raise ValueError("Staged predecessor differs")
    with maintenance_slot():
        old = {p:protected_bytes(TARGET/p) for p in OLD}
        observed = {p:blob(raw) for p,raw in old.items()}
        if observed == NEW:
            residency("--verify")
            print("ALREADY SELECTED AND RESIDENT", flush=True)
            return
        if observed != OLD:
            raise ValueError("Installed bytes differ; reconcile before changing them")
        backup = Path(mkdtemp(prefix="penny-research-selection.", dir="/var/backups"))
        for p, raw in old.items():
            (backup/p.name).write_bytes(raw)
        print("BACKUP:", backup, flush=True)
        try:
            atomic_install(TARGET/ENTRY, new[ENTRY])
            residency("")
            atomic_install(TARGET/MODEL, new[MODEL])
            residency("--verify")
        except Exception:
            logger.exception("Selection failed; restoring exact predecessor")
            try:
                for p, raw in old.items():
                    atomic_install(TARGET/p, raw)
                residency("--restore")
            except Exception:
                logger.exception("Restoration incomplete; reconcile before further work")
                raise
            raise
        print("RESEARCH ENDPOINT SELECTED — cross-host test still required", flush=True)


def main():
    try:
        if sys.platform != "linux" or os.geteuid() != 0:
            raise ValueError("Explicit Linux owner maintenance required")
        os.umask(0o077)
        reconcile()
        return 0
    except Exception:
        logger.exception("Research endpoint reconciliation stopped")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
