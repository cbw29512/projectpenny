"""Bounded, dashboard-only recovery for the existing Little Brother timer."""
import errno
import fcntl
import http.client
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile
import time

LOG = logging.getLogger(__name__)
UNIT = "penny-command-center.service"
PATH = Path.home() / ".local/state/penny-watchdog/dashboard-recovery.json"
COOLDOWN = 300


def decide(old, observed, now):
    """Persist only confirmed consecutive failures and the last restart attempt."""
    failures = old["failures"] + 1 if observed == "failed" else 0
    attempt = failures >= 2 and now - old["last_attempt"] >= COOLDOWN
    return {"failures": 0 if attempt else min(failures, 2),
            "last_attempt": now if attempt else old["last_attempt"],
            "observed": observed}, attempt


def observe():
    # A stopped service may be intentionally held. Never start it.
    try:
        result = subprocess.run(["systemctl", "--user", "is-active", UNIT],
                                capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired) as exc:
        LOG.warning("Dashboard service state unavailable: %s", exc)
        return "unknown"
    # An unavailable service-state query is not evidence of inactivity.
    state = result.stdout.strip()
    if result.returncode != 0 or state != "active":
        return "inactive" if state in ("inactive", "failed", "deactivating") else "unknown"
    conn = http.client.HTTPConnection("127.0.0.1", 8788, timeout=4)
    try:
        conn.request("GET", "/api/status")
        response = conn.getresponse()
        if response.status == 200:
            return "healthy"
        return "failed" if 500 <= response.status < 600 else "unknown"
    except OSError as exc:
        # Slow upstream telemetry is not proof of a failed dashboard.
        return "failed" if exc.errno == errno.ECONNREFUSED else "unknown"
    except http.client.HTTPException:
        return "unknown"
    finally:
        conn.close()


def read_state(path):
    if not path.exists():
        return {"failures": 0, "last_attempt": 0}
    data = json.loads(path.read_text(encoding="utf-8"))
    if (type(data.get("failures")) is not int or not 0 <= data["failures"] <= 2
            or type(data.get("last_attempt")) not in (int, float)
            or not 0 <= data["last_attempt"] < float("inf")):
        raise ValueError("Invalid recovery state; refusing restart")
    return data


def persist(path, data):
    # Write the cooldown before issuing any restart, even if systemctl fails.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                     dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(data, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        except Exception:
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def cycle(path=PATH):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.with_suffix(".lock").open("a") as lock:
        # The timer normally serializes execution; also exclude manual overlap.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old = read_state(path)
        observed = observe()
        data, attempt = decide(old, observed, time.time())
        persist(path, data)
        LOG.info("Dashboard health=%s failures=%d", observed, data["failures"])
        if attempt:
            LOG.warning("Confirmed dashboard failure; requesting bounded restart")
            # try-restart preserves a service stopped between probe and action.
            subprocess.run(["systemctl", "--user", "--no-block", "try-restart", UNIT],
                           check=True, timeout=4)
            LOG.info("Restart requested; next watchdog cycle verifies health")
        return data


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        cycle()
    except Exception:
        LOG.exception("Dashboard recovery cycle failed")
        raise SystemExit(1)
