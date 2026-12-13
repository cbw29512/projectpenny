"""Exact owner-held policy recovery. Never release a task or invent a baseline."""
import logging
import os
from pathlib import Path
import stat

logger = logging.getLogger(__name__)
MAX_BYTES = 8 * 1024 * 1024
ORIGINAL = "original-policy.json"
CANDIDATE = "candidate-policy.json"


def read_backup(root_fd, name):
    """Read only private regular backup files, including legacy named backups."""
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                or before.st_nlink != 1 or before.st_mode & 0o077
                or not 0 < before.st_size <= MAX_BYTES):
            raise ValueError("Unsafe policy recovery file")
        raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size
                or (before.st_mtime_ns,before.st_ctime_ns) !=
                   (after.st_mtime_ns,after.st_ctime_ns)):
            raise ValueError("Policy recovery file changed")
        return raw


def verify_pair(backup, current, desired, *, prepare, open_root):
    """Only exact original or exact regenerated candidate can be recovered."""
    try:
        fd = open_root(backup)
        try:
            original = read_backup(fd, ORIGINAL)
            candidate = read_backup(fd, CANDIDATE)
        finally:
            os.close(fd)
        regenerated = prepare(original)
        if (original == candidate or candidate != regenerated
                or candidate != desired or current not in (original,candidate)):
            raise ValueError("Policy recovery pair differs from exact migration")
        return original, candidate
    except Exception as exc:
        logger.error("Policy recovery pair refused (%s)",type(exc).__name__)
        raise


def prepare_backup(backup, current, desired, *, prepare, open_root, write):
    """Keep existing bytes immutable; create a fresh pair before gateway stop."""
    try:
        backup = Path(backup)
        if not os.path.lexists(backup):
            if current == desired:
                raise ValueError("Cannot reconstruct missing predecessor backup")
            backup.mkdir(mode=0o700)
            os.close(open_root(backup))
            write(backup / ORIGINAL,current,0o600)
            write(backup / CANDIDATE,desired,0o600)
        return verify_pair(backup,current,desired,prepare=prepare,open_root=open_root)
    except Exception as exc:
        logger.error("Policy backup preparation stopped (%s)",type(exc).__name__)
        raise


def recover_stopped(*, check, publish, verify, pids, service, wait):
    """Explicit recovery from a verified pair with the native gateway stopped."""
    try:
        check()
        if pids():
            raise ValueError("Expected stopped gateway for recovery")
        publish()
        check()
        verify()
        if pids():
            raise ValueError("Gateway reappeared during recovery")
        service("start")
        wait(True)
        if len(pids()) != 1:
            raise ValueError("Expected one recovered gateway")
        verify()
    except Exception as exc:
        logger.error("Held recovery stopped (%s); preserve original evidence",type(exc).__name__)
        raise


def gateway_lifecycle(cli,pids):
    """Reuse the native owner gateway command with bounded PID readback."""
    import subprocess
    from time import sleep
    def service(action):
        try:
            subprocess.run([str(cli),"-p","default","gateway",action],
                stdin=subprocess.DEVNULL,check=True,timeout=150)
        except Exception as exc:
            logger.error("Gateway service operation stopped (%s)",type(exc).__name__)
            raise
    def wait(running):
        for _ in range(40):
            if bool(pids())==running:
                return
            sleep(0.5)
        raise RuntimeError("Gateway did not reach requested state")
    return service,wait
