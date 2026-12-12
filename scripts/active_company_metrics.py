"""Read-only extension to the active AnimationStudio operations API."""
import json
import logging
from pathlib import Path
from time import time

from company_metrics_support.command_metrics_transport import validate_agent_usage, validate_qualification
from company_metrics_support.read_hermes_agent_usage import read_usage

logger = logging.getLogger(__name__)


def qualification():
    """Read the installer-verified historical summary, never raw model evidence."""
    try:
        path = Path(__file__).with_name("qc-qualification.json")
        with path.open("rb") as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            raise ValueError("Oversized qualification summary")
        return validate_qualification(json.loads(raw))
    except Exception as exc:
        logger.warning("Qualification summary unavailable (%s)", type(exc).__name__)
        return None


def project(data, now=None):
    """Only expose selected counters. Do not modify the existing task authority."""
    now = int(time()) if now is None else now
    remote = data.pop("agent_usage", None)
    try:
        remote = remote if isinstance(remote, dict) and data.get("connection") == "LIVE" else {}
        return {
            "schema": 1,
            "usage": {role: validate_agent_usage(remote.get(role), now, role)
                      for role in ("penny", "qc")} | {
                          "research": read_usage(Path.home()/".hermes", "research", now=now)},
            "qualification": qualification(),
            # The active mentor feed does not authenticate product review receipts.
            # Missing evidence is neither a pass nor a zero.
            "product_reviews": None,
        }
    except Exception as exc:
        logger.warning("Company metrics unavailable (%s)", type(exc).__name__)
        return {"schema": 1, "usage": {}, "qualification": None, "product_reviews": None}
