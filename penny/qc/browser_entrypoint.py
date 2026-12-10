"""Browser endpoint adapter for an externally isolated Linux service.

Network namespace checks are necessary, not sufficient for hostile HTML.
Do not commission this entrypoint until filesystem/process containment and
the dedicated forced-command route have been independently qualified.
"""
import argparse
from hashlib import sha256
import logging
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import sys
import tempfile

from .browser_target import serve_browser_once
from .browser_containment import verify_containment
from .common import exact_object, digest
from penny.runtime.research_entrypoint import load_protected_json, deadline, admission

logger=logging.getLogger(__name__)
ACCOUNT="penny-browser-link"


def validate_environment(config):
    """Reject execution outside the dedicated account and isolated network."""
    try:
        exact_object(config,("host_netns","node"),"browser runtime")
        if (sys.platform!="linux" or os.getuid()==0
                or pwd.getpwuid(os.getuid()).pw_name!=ACCOUNT):
            raise ValueError("Dedicated nonroot browser account required")
        host=config["host_netns"]
        if (type(host) is not str or not re.fullmatch(r"net:\[\d+\]",host)
                or os.readlink("/proc/self/ns/net")==host
                or any(name!="lo" for _,name in socket.if_nameindex())):
            raise ValueError("Isolated browser network required")
        node=Path(config["node"])
        if (not node.is_absolute() or node.resolve(strict=True)!=node
                or not node.is_file() or not os.access(node,os.X_OK)):
            raise ValueError("Canonical installed Node executable required")
        for p in (node,*node.parents):
            info=p.stat()
            if info.st_uid!=0 or info.st_mode&0o022:
                raise ValueError("Node executable or ancestry is writable")
        return node,host
    except Exception:
        logger.warning("Browser runtime environment refused")
        raise


def build_runner(config, *, trial):
    """Adapt the existing browser trial without executing producer Node code."""
    node,host=validate_environment(config)

    def run(raw, *, mode):
        try:
            validate_environment(config)
            with tempfile.TemporaryDirectory(prefix="penny-browser-") as directory:
                candidate=Path(directory)/"index.html"
                candidate.write_bytes(raw)
                return trial(candidate,sha256(raw).hexdigest(),node,host,mode=mode)
        except Exception as exc:
            logger.warning("Browser runtime trial stopped (%s)",type(exc).__name__)
            raise
    return run


def installed_revision():
    """Read a fixed root-owned revision marker; never use request paths."""
    try:
        path=Path("/opt/penny-browser-link/revision")
        if path.resolve(strict=True)!=path:
            raise ValueError("Noncanonical browser runtime revision")
        for parent in path.parents:
            info=parent.stat()
            if info.st_uid!=0 or info.st_mode&0o022 or not stat.S_ISDIR(info.st_mode):
                raise ValueError("Unprotected browser runtime revision ancestry")
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as stream:
            info=os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0
                    or info.st_mode&0o022 or info.st_nlink!=1):
                raise ValueError("Unprotected browser runtime revision")
            raw=stream.read(42)
        if len(raw)!=41 or raw[-1:]!=b"\n":
            raise ValueError("Invalid browser revision marker")
        return digest(raw[:-1].decode("ascii"),"installed browser revision",lengths=(40,))
    except Exception:
        logger.warning("Installed browser revision unavailable")
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",required=True)
    parser.add_argument("--state",required=True)
    args=parser.parse_args()
    try:
        os.umask(0o077)
        # Reuse the existing nonblocking private-directory admission lock.
        # The browser service has its own dedicated state directory.
        with admission(args.state):
            config=load_protected_json(args.config)
            validate_environment(config)
            verify_containment(config)
            from scripts.run_profit_browser_trial import trial
            runner=build_runner(config,trial=trial)
            with deadline(195):
                serve_browser_once(sys.stdin.buffer,sys.stdout.buffer,runner=runner,
                                   runtime_revision=installed_revision())
        return 0
    except Exception as exc:
        logger.error("Browser endpoint stopped (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
