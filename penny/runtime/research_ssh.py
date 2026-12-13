"""Dedicated authenticated Research channel; never reuse reviewer credentials.

Deployment must independently pin the host and restrict this identity on the
target to the matching fixed one-request command. Not a deployment utility.
"""
from dataclasses import dataclass
from ipaddress import IPv4Address
import logging
import os
from pathlib import Path
import stat

from penny.qc.common import exact_object
from penny.runtime.research_pipe import exchange_pipe

logger = logging.getLogger(__name__)
USER = "penny-research-link"
COMMAND = "penny-research-exchange-v1"


@dataclass(frozen=True)
class ResearchLink:
    host: str
    identity: str
    known_hosts: str


def parse_link(row, *, workspace, protected_paths=()):
    """Accept only a protected configuration with private canonical files."""
    try:
        exact_object(row, ("host", "identity", "known_hosts"), "Research link")
        cfg = ResearchLink(**row)
        if type(cfg.host) is not str or str(IPv4Address(cfg.host)) != cfg.host:
            raise ValueError("Research link requires a canonical IPv4 host")
        for value in (cfg.identity, cfg.known_hosts):
            if (type(value) is not str or not value
                    or any(c.isspace() or ord(c)<32 or c in "%\\\"'" for c in value)):
                raise ValueError("Unsafe Research credential path")
            path = Path(value)
            if not path.is_absolute() or path.resolve(strict=True) != path:
                raise ValueError("Noncanonical Research credential path")
            for root in (workspace, *protected_paths):
                if path.is_relative_to(Path(root)):
                    raise ValueError("Research credential overlaps task or protected storage")
            info = path.stat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1):
                raise ValueError("Research credential must be private and service-owned")
        if cfg.identity == cfg.known_hosts:
            raise ValueError("Separate Research identity and host pin required")
        return cfg
    except Exception as exc:
        logger.warning("Research link configuration refused (%s)", type(exc).__name__)
        raise


def command(cfg):
    """No model-controlled command, destination, forwarding, or shell options."""
    return ["/usr/bin/ssh", "-T", "-F", "/dev/null", "-i", cfg.identity,
            "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
            "-o", "IdentityAgent=none", "-o", "StrictHostKeyChecking=yes",
            "-o", "UserKnownHostsFile="+cfg.known_hosts,
            "-o", "GlobalKnownHostsFile=/dev/null",
            "-o", "HostKeyAlgorithms=ssh-ed25519",
            "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no",
            "-o", "ForwardX11=no", "-o", "UpdateHostKeys=no",
            "-o", "PermitLocalCommand=no", "-o", "ConnectTimeout=5",
            "-o", "ConnectionAttempts=1", USER+"@"+cfg.host, COMMAND]


def send(cfg, raw, *, workspace, protected_paths=(), max_response_bytes, timeout):
    try:
        if type(cfg) is not ResearchLink:
            raise ValueError("Explicit Research link required")
        # Recheck at the point of use, not just when reading policy.
        parse_link({"host": cfg.host, "identity": cfg.identity,
                    "known_hosts": cfg.known_hosts}, workspace=workspace,
                   protected_paths=protected_paths)
        return exchange_pipe(command(cfg), raw,
                             max_response_bytes=max_response_bytes, timeout=timeout)
    except Exception as exc:
        logger.warning("Authenticated Research exchange failed (%s)", type(exc).__name__)
        raise
