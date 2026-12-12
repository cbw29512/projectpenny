"""Owner-approved commissioning for the protected native web policy.

The existing immutable owner policy publication is the trust boundary.
An attestation is not generated from candidate HTML or diagnostic results.
Actual host and producer/reviewer isolation must be verified by the owner
before approving the exact policy digest. No self-certification is allowed.
"""
from dataclasses import dataclass
from hashlib import sha256
import logging
from pathlib import Path

from .browser_credentials import BrowserReference
from .common import digest, exact_object, text
from .containment_audit import read_bounded

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BrowserCommissioning:
    task_id: str
    credential_sha256: str
    runtime_revision: str
    browser: str
    identity_sha256: str
    known_hosts_sha256: str
    diagnostic_sha256: str
    host_isolation_sha256: str
    reviewer_isolation_sha256: str


def parse_commissioning(row, reference):
    """Only an explicitly approved, task/credential-bound owner policy qualifies."""
    try:
        exact_object(row, ("schema", "authority", "task_id", "credential_sha256",
            "runtime_revision", "browser", "identity_sha256", "known_hosts_sha256",
            "diagnostic_sha256", "host_isolation_sha256", "reviewer_isolation_sha256"),
            "browser commissioning")
        if (type(reference) is not BrowserReference
                or row["schema"] != "penny.browser-commissioning/v1"
                or row["authority"] != "owner-approved-physical-and-role-isolation"
                or row["task_id"] != reference.task_id
                or row["credential_sha256"] != reference.credential_sha256):
            raise ValueError("Browser commissioning identity or authority differs")
        values = {k: v for k, v in row.items() if k not in ("schema", "authority")}
        for k in ("credential_sha256", "identity_sha256", "known_hosts_sha256",
                  "diagnostic_sha256", "host_isolation_sha256", "reviewer_isolation_sha256"):
            digest(values[k], k)
        proofs = [values[k] for k in ("diagnostic_sha256", "host_isolation_sha256",
                                     "reviewer_isolation_sha256")]
        if len(set(proofs)) != 3 or "0"*64 in proofs:
            raise ValueError("Distinct independently approved evidence required")
        digest(values["runtime_revision"], "approved browser runtime", lengths=(40,))
        text(values["browser"], "approved browser version", 200, r"Chrome/[0-9]+(?:\.[0-9]+){3}")
        return BrowserCommissioning(**values)
    except Exception as exc:
        logger.warning("Browser commissioning refused (%s)", type(exc).__name__)
        raise


def verify_credentials(commissioning, cfg):
    """Detect changed keys or host pins before sending any candidate bytes."""
    try:
        if type(commissioning) is not BrowserCommissioning:
            raise ValueError("Protected browser commissioning required")
        for path, expected in ((cfg.identity, commissioning.identity_sha256),
                               (cfg.known_hosts, commissioning.known_hosts_sha256)):
            if sha256(read_bounded(Path(path), 65536)).hexdigest() != expected:
                raise ValueError("Commissioned browser credentials changed")
    except Exception as exc:
        logger.warning("Commissioned browser credential check refused (%s)", type(exc).__name__)
        raise


def commissioned_runner(commissioning, cfg, runner):
    """Require approved credentials and browser version on every exchange."""
    verify_credentials(commissioning, cfg)

    def run(raw, *, mode):
        try:
            verify_credentials(commissioning, cfg)
            result = runner(raw, mode=mode)
            if (result.get("browser") != commissioning.browser
                    or result.get("runtime_revision") != commissioning.runtime_revision):
                raise ValueError("Commissioned browser version or runtime revision changed")
            verify_credentials(commissioning, cfg)
            return result
        except Exception as exc:
            logger.warning("Commissioned browser execution refused (%s)", type(exc).__name__)
            raise

    return run
