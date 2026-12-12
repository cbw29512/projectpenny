"""Existing observer extension; bounded native review projection, no new service."""
import json
import logging
from pathlib import Path
import subprocess
from time import monotonic, time

from company_metrics_support.review_metrics_transport import validate_review_metrics

logger = logging.getLogger(__name__)
ROOT = Path(__file__).parent
# Existing verified native environment, not the animation observer's Python.
# Provisioned by the owner-side installer; no command or path from task text.
CONFIG = ROOT/"review-export.json"
_last_attempt = None
_last_result = None


def observe_reviews():
    """Refresh at most every 30 seconds inside the existing observer loop."""
    global _last_attempt, _last_result
    try:
        tick = monotonic()
        if _last_attempt is None or tick-_last_attempt >= 30:
            _last_attempt = tick
            _last_result = None
            with CONFIG.open("rb") as stream:
                raw = stream.read(4097)
            if len(raw)>4096:
                raise ValueError("Oversized observer configuration")
            cfg = json.loads(raw)
            if set(cfg) != {"python","exporter","hermes_root"}:
                raise ValueError("Unexpected observer configuration")
            for key in cfg:
                p = Path(cfg[key])
                if not p.is_absolute() or not p.exists():
                    raise ValueError("Native exporter unavailable")
            # Clean environment, no inherited model/provider credentials.
            env = {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
                   "HERMES_HOME": str(Path.home()/".hermes/profiles/penny")}
            run = subprocess.run([cfg["python"], "-I", "-B", cfg["exporter"],
                                  "--hermes-root", cfg["hermes_root"], "--discover-approved"],
                                 env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=10, check=True)
            if len(run.stdout)>8192:
                raise ValueError("Oversized aggregate")
            _last_result = validate_review_metrics(json.loads(run.stdout), int(time()))
        # Keep the original sample time. Stale cache is not live evidence.
        return validate_review_metrics(_last_result, int(time()))
    except Exception as exc:
        logger.warning("Product review telemetry unavailable (%s)", type(exc).__name__)
        return None
