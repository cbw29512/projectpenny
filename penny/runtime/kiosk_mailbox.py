"""Read only the existing private mailbox screen projection; no network or DB."""
import json
import logging
import os
import stat
from pathlib import Path

logger = logging.getLogger(__name__)
PROJECTION = Path("/var/lib/penny-mailbox-display/state.json")
LIMIT = 65536


def mailbox_snapshot(path=PROJECTION):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= LIMIT:
                raise ValueError("invalid mailbox projection")
            body = stream.read(LIMIT + 1)
            after = os.fstat(stream.fileno())
        if (len(body) != info.st_size or len(body) > LIMIT
                or (info.st_mtime_ns, info.st_ctime_ns) !=
                   (after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError("mailbox projection changed")
        value = json.loads(body)
        if type(value) is not dict or value.get("schema") != "penny-kiosk-mailbox/v1":
            raise ValueError("invalid mailbox schema")
        return body
    except Exception as exc:
        logger.warning("Private mailbox screen read refused (%s)", type(exc).__name__)
        raise
