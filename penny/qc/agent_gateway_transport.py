"""Bounded metadata-only gateway health for the two fixed MacBook profiles."""
from concurrent.futures import ThreadPoolExecutor
import logging
from pathlib import Path
import re
import subprocess
from time import time

logger = logging.getLogger(__name__)
PROFILES = ("penny", "qc")
STATES = ("online", "parked", "down", "unknown")


def classify_gateway(output, returncode):
    # Match the observed multiplexer success text; never interpret any PID
    # or generic process existence as proof that a named profile is served.
    clean = re.sub(r"\x1b\[[0-9;]*m", "", output)
    if re.search(r"(?im)^\s*(?:[✓✗]\s*)?(?:Gateway(?: is)?\s+)?parked\b", clean):
        return "parked"
    if re.search(r"(?im)^\s*(?:[✓✗]\s*)?Gateway (?:is )?not running\b", clean):
        return "down"
    if returncode == 0 and re.search(
            r"(?m)^\s*(?:✓\s*)?Gateway is running via the default-profile multiplexer\s*$", clean):
        return "online"
    return "unknown"


def probe_gateway(profile, root):
    state = "unknown"
    try:
        if profile not in PROFILES:
            raise ValueError("Unexpected profile")
        # Both aliases are locally installed; no request-controlled arguments.
        alias = Path(root) / ".local/bin" / profile
        result = subprocess.run([str(alias), "gateway", "status"], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=3, check=False)
        if len(result.stdout) + len(result.stderr) > 16384:
            raise ValueError("Gateway status output exceeds limit")
        state = classify_gateway((result.stdout + result.stderr).decode("utf-8"), result.returncode)
    except Exception as exc:
        logger.warning("Profile gateway probe unavailable (%s)", type(exc).__name__)
    return {"state": state, "checked_at": int(time())}


def read_agent_gateways(root):
    # Both probes run in parallel to preserve the existing 15s SSH deadline.
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = workers.map(lambda name: probe_gateway(name, root), PROFILES)
        return dict(zip(PROFILES, results))


def validate_agent_gateways(row, now):
    if row is None:
        return None
    try:
        if type(row) is not dict or set(row) != set(PROFILES):
            raise ValueError("Invalid gateway profile set")
        for value in row.values():
            if (type(value) is not dict or set(value) != {"state", "checked_at"}
                    or value["state"] not in STATES
                    or type(value["checked_at"]) is not int
                    or not 0 <= value["checked_at"] <= now + 2):
                raise ValueError("Invalid gateway health")
        return {key: dict(value) for key, value in row.items()}
    except Exception as exc:
        logger.warning("Gateway health rejected (%s)", type(exc).__name__)
        return None
