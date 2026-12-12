"""Protected remote reviewer configuration and per-review adapter lifecycle."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from ipaddress import IPv4Address
import logging
import os
from pathlib import Path
import stat

from .common import exact_object, integer
from .local_forward import local_forward
from .remote_client import RemoteClient
from .remote_transport import ProxyTransport
from .semantic_adapter import SemanticAdapter
from .reviewer_credentials import ReviewerReference, read_reviewer

logger = logging.getLogger(__name__)
QC_PORT = 18883


@dataclass(frozen=True)
class RemoteReview:
    host: str
    key: str
    known: str
    token: str = field(repr=False)
    max_health_age: int = 90


def parse_remote(row, *, workspace):
    """Only trusted protected deployment policy can select remote credentials."""
    try:
        exact_object(row,("host","key","known","token","max_health_age"),"remote reviewer")
        cfg = RemoteReview(**row)
        if str(IPv4Address(cfg.host)) != cfg.host:
            raise ValueError("Remote reviewer requires a canonical IPv4 host")
        if not 1 <= integer(cfg.max_health_age,"health age",300):
            raise ValueError("Invalid health age")
        # Reuse credential validator without opening a connection.
        ProxyTransport(port=QC_PORT,token=cfg.token,timeout=1,
                       max_request_bytes=1,max_response_bytes=1)
        workspace = Path(workspace)
        for value in (cfg.key,cfg.known):
            p=Path(value)
            if (not p.is_absolute() or p.resolve(strict=True)!=p
                    or p.is_relative_to(workspace) or not p.is_file()):
                raise ValueError("Unsafe remote reviewer credential path")
            info=p.stat()
            if (info.st_uid!=os.getuid() or info.st_nlink!=1
                    or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077):
                raise ValueError("Remote credential must be private and service-owned")
        if cfg.key==cfg.known:
            raise ValueError("Separate identity and host pin required")
        return cfg
    except Exception as exc:
        logger.warning("Remote review configuration refused (%s)",type(exc).__name__)
        raise


@contextmanager
def open_review_adapter(policy):
    """Select only the protected route; never fall back after a remote failure."""
    try:
        remote=getattr(policy,"remote",None)
        model=policy.review_policy.model if policy.review_policy.semantic_map else None
        if remote is None:
            yield SemanticAdapter(model) if model is not None else None
            return
        if type(remote) is ReviewerReference:
            remote = parse_remote(read_reviewer(remote), workspace=policy.submission.workspace)
        if (type(remote) is not RemoteReview or model is None
                or policy.review.worker_id!="nucbox-qc"):
            raise ValueError("Remote review requires explicit semantic inspection")
        # Revalidate credential files just before use. Deployment must also
        # protect these paths and the process from the producer's sandbox.
        parse_remote({"host":remote.host,"key":remote.key,"known":remote.known,
                      "token":remote.token,"max_health_age":remote.max_health_age},
                     workspace=policy.submission.workspace)
        with local_forward({"host":remote.host,"user":"penny-qc-link","key":remote.key,
                            "known":remote.known,"qc_port":QC_PORT}) as port:
            transport=ProxyTransport(port=port,token=remote.token,
                timeout=model.timeout_seconds+5,max_request_bytes=2*1024*1024,
                max_response_bytes=model.max_response_bytes)
            client=RemoteClient(transport,model,limits=policy.limits,
                                max_health_age=remote.max_health_age)
            if client.health()["status"]!="ready":
                raise RuntimeError("Configured remote reviewer is unavailable")
            yield client
    except Exception as exc:
        logger.warning("Bound reviewer route stopped (%s)",type(exc).__name__)
        raise
