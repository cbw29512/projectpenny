"""Fixed authenticated browser transport for a separately provisioned executor.

This client does not establish target isolation. The target must enforce a
dedicated forced command and independently qualified OS containment.
"""
from dataclasses import dataclass
from hashlib import sha256
from ipaddress import IPv4Address
import base64
import logging
import os
from pathlib import Path
import stat

from .common import canonical_bytes, exact_object, digest
from .ollama_transport import strict_json
from penny.runtime.research_pipe import exchange_pipe

logger=logging.getLogger(__name__)
USER="penny-browser-link"
COMMAND="penny-browser-exchange-v1"
MAX_HTML=256*1024
MAX_REPLY=256*1024


@dataclass(frozen=True)
class BrowserLink:
    host: str
    identity: str
    known_hosts: str


def parse_browser_link(row, *, protected_paths):
    try:
        exact_object(row,("host","identity","known_hosts"),"browser link")
        cfg=BrowserLink(**row)
        if type(cfg.host) is not str or str(IPv4Address(cfg.host))!=cfg.host:
            raise ValueError("Canonical browser host required")
        for value in (cfg.identity,cfg.known_hosts):
            if (type(value) is not str or not value or any(
                    c.isspace() or ord(c)<32 or c in "%\\\"'" for c in value)):
                raise ValueError("Unsafe browser credential path")
            p=Path(value)
            if (not p.is_absolute() or p.resolve(strict=True)!=p
                    or any(p.is_relative_to(Path(root)) for root in protected_paths)):
                raise ValueError("Browser credential overlaps protected storage")
            info=p.stat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
                    or info.st_nlink!=1 or info.st_mode&0o077):
                raise ValueError("Browser credential must be private and service-owned")
        if cfg.identity==cfg.known_hosts:
            raise ValueError("Separate identity and host pin required")
        return cfg
    except Exception:
        logger.warning("Browser link configuration refused")
        raise


def command(cfg):
    return ["/usr/bin/ssh","-T","-F","/dev/null","-i",cfg.identity,
            "-o","BatchMode=yes","-o","IdentitiesOnly=yes","-o","IdentityAgent=none",
            "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+cfg.known_hosts,
            "-o","GlobalKnownHostsFile=/dev/null","-o","HostKeyAlgorithms=ssh-ed25519",
            "-o","ClearAllForwardings=yes","-o","ForwardAgent=no","-o","ForwardX11=no",
            "-o","UpdateHostKeys=no","-o","PermitLocalCommand=no","-o","ConnectTimeout=5",
            "-o","ConnectionAttempts=1",USER+"@"+cfg.host,COMMAND]


def open_browser_runner(cfg, *, protected_paths, runtime_revision=None):
    """Create a fixed runner closure from trusted deployment configuration."""
    try:
        if type(cfg) is not BrowserLink:
            raise ValueError("Explicit browser link required")
        if runtime_revision is not None:
            digest(runtime_revision,"approved browser runtime",lengths=(40,))
        roots=tuple(protected_paths)
        row={"host":cfg.host,"identity":cfg.identity,"known_hosts":cfg.known_hosts}
        parse_browser_link(row,protected_paths=roots)

        def run(raw, *, mode):
            try:
                parse_browser_link(row,protected_paths=roots)
                if (type(raw) is not bytes or not 0<len(raw)<=MAX_HTML
                        or mode not in ("functional","layout")):
                    raise ValueError("Invalid browser execution input")
                expected=sha256(raw).hexdigest()
                frame={"schema":"penny.browser-exchange/v1",
                    "mode":mode,"artifact_sha256":expected,
                    "html":base64.b64encode(raw).decode("ascii")}
                if runtime_revision is not None:
                    frame.update(schema="penny.browser-exchange/v2",
                                 runtime_revision=runtime_revision)
                request=canonical_bytes(frame)
                reply=exchange_pipe(command(cfg),request,max_response_bytes=MAX_REPLY,timeout=210)
                result=strict_json(reply.decode("utf-8",errors="strict"))
                if (type(result) is not dict or result.get("artifact_sha256")!=expected
                        or result.get("mode")!=mode
                        or (runtime_revision is not None and
                            result.get("runtime_revision")!=runtime_revision)):
                    raise ValueError("Browser response identity mismatch")
                return result
            except Exception as exc:
                logger.warning("Authenticated browser exchange stopped (%s)",type(exc).__name__)
                raise
        return run
    except Exception:
        logger.warning("Browser runner configuration refused")
        raise
