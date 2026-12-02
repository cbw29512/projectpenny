"""Mac-side durable receiver storage, independent of Penny's PostgreSQL database."""
import logging
import os
from pathlib import Path
import sqlite3
import stat
from contextlib import contextmanager

logger = logging.getLogger(__name__)
DB_NAME = "mentor-receiver.sqlite3"
VERSION = 1
MAX_RECORDS = 4096
SCHEMA = """
CREATE TABLE assignment (
 assignment_id TEXT PRIMARY KEY CHECK(length(assignment_id)=64),
 nonce TEXT NOT NULL UNIQUE,
 request_sha256 TEXT NOT NULL CHECK(length(request_sha256)=64),
 deadline INTEGER NOT NULL,
 reserved_at INTEGER NOT NULL,
 phase TEXT NOT NULL CHECK(phase IN ('reserved','completed','uncertain','closed')),
 reply BLOB,
 closure_sha256 TEXT CHECK(closure_sha256 IS NULL OR length(closure_sha256)=64),
 CHECK((phase='completed' AND reply IS NOT NULL AND length(reply)<=8192)
       OR (phase<>'completed' AND reply IS NULL)),
 CHECK((phase='closed' AND closure_sha256 IS NOT NULL)
       OR (phase<>'closed' AND closure_sha256 IS NULL))
);
CREATE UNIQUE INDEX one_active ON assignment((1))
 WHERE phase IN ('reserved','uncertain');
CREATE TRIGGER identity_immutable BEFORE UPDATE ON assignment
 WHEN NEW.assignment_id<>OLD.assignment_id OR NEW.nonce<>OLD.nonce
 OR NEW.request_sha256<>OLD.request_sha256 OR NEW.deadline<>OLD.deadline
 OR NEW.reserved_at<>OLD.reserved_at
 OR NOT ((OLD.phase='reserved' AND NEW.phase IN ('completed','uncertain'))
      OR (OLD.phase='uncertain' AND NEW.phase='closed'))
 BEGIN SELECT RAISE(ABORT,'invalid receiver transition'); END;
CREATE TRIGGER no_delete BEFORE DELETE ON assignment
 BEGIN SELECT RAISE(ABORT,'receiver history retained'); END;
PRAGMA user_version=1;
"""


def _path(directory):
    # Dedicated POSIX account and private, pre-created directory required.
    directory=Path(directory)
    if not directory.is_absolute():
        raise ValueError("absolute receiver directory required")
    info=directory.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid()
            or stat.S_IMODE(info.st_mode)!=0o700):
        raise PermissionError("unsafe receiver directory")
    return directory/DB_NAME


def initialize(directory,*,confirmed=False):
    """Explicit first installation only. Never recreate missing state on startup."""
    fd=None
    conn=None
    try:
        if confirmed is not True:
            raise PermissionError("receiver initialization not confirmed")
        path=_path(directory)
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        os.close(fd)
        fd=None
        conn=sqlite3.connect(path,timeout=5)
        conn.execute("PRAGMA synchronous=FULL")
        conn.executescript("BEGIN IMMEDIATE;"+SCHEMA+"COMMIT;")
        return path
    except Exception as exc:
        # Leave failed initialization on disk for operator inspection.
        logger.error("Receiver initialization failed (%s)",type(exc).__name__)
        raise
    finally:
        if fd is not None:
            os.close(fd)
        if conn is not None:
            conn.close()


@contextmanager
def transaction(directory):
    """Atomic reservation or completion; no implicit database creation."""
    conn=None
    try:
        path=_path(directory)
        info=path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
                or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o600):
            raise PermissionError("unsafe receiver database")
        conn=sqlite3.connect(path.as_uri()+"?mode=rw",uri=True,timeout=5)
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA trusted_schema=OFF")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=VERSION:
            raise RuntimeError("unexpected receiver schema")
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception as exc:
        if conn is not None:
            conn.rollback()
        logger.error("Receiver transaction failed (%s)",type(exc).__name__)
        raise
    finally:
        if conn is not None:
            conn.close()
