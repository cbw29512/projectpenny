"""Private on-disk receipts; atomic creation and serialized operator access."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import stat
import tempfile

from .protocol import canonical, unique_pairs, uuid_text


def private_read(path, maximum=32768):
    fd = os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1
                or not 0 < info.st_size <= maximum):
            raise PermissionError("unsafe private file")
        raw = source.read(maximum+1)
        after = os.fstat(source.fileno())
        if (len(raw) != info.st_size or (info.st_mtime_ns,info.st_ctime_ns)
                != (after.st_mtime_ns,after.st_ctime_ns)):
            raise ValueError("unstable private file")
        return raw


class Ledger:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        info = self.root.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077):
            raise PermissionError("unsafe mailbox directory")

    @contextmanager
    def locked(self):
        fd = os.open(self.root/"adapter.lock",
                     os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"rb") as lock:
            info = os.fstat(lock.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1):
                raise PermissionError("unsafe lock")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            yield

    def path(self, phase, key):
        if phase not in {"inbox","admitted","draft","pending","sent"} or not uuid_text(key):
            raise ValueError("invalid receipt identity")
        return self.root/f"{phase}-{key}.json"

    def read(self, phase, key):
        try:
            return json.loads(private_read(self.path(phase,key)),object_pairs_hook=unique_pairs)
        except FileNotFoundError:
            return None

    def put(self, phase, key, value):
        # A changed receipt is a conflict, never silently overwrite history.
        prior = self.read(phase,key)
        if prior is not None:
            if prior != value:
                raise ValueError("receipt conflict")
            return
        dest = self.path(phase,key)
        fd, name = tempfile.mkstemp(dir=self.root,prefix=".receipt-")
        try:
            with os.fdopen(fd,"wb") as output:
                output.write(canonical(value).encode())
                output.flush()
                os.fsync(output.fileno())
            os.link(name,dest)
            os.unlink(name)
            directory = os.open(self.root,os.O_DIRECTORY|os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(name):
                os.unlink(name)
