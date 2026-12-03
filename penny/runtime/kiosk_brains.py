"""Read-only fixed loopback model health; independent of database and inference."""
import http.client
import json
import logging
import threading
import time

logger = logging.getLogger(__name__)
MODELS = (
    ("local", 11434, "qwen3:14b", None),
    ("mac", 21434, "qwen3.8:27b-q4_K_M",
     "25b843619e944cd0ae6069f94ff4e5e26a16e109ccbc0a66a0f05979ed70098e"),
)
LIMIT = 262144


def probe(spec):
    """A loaded runner is ready, not proof it is generating tokens."""
    name, port, model, digest = spec
    conn = None
    status = "unknown"
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        conn.request("GET", "/api/ps")
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("model health HTTP error")
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("model health response too large")
        rows = json.loads(raw)["models"]
        if type(rows) is not list or any(type(r) is not dict for r in rows):
            raise ValueError("invalid model health response")
        matches = [r for r in rows if r.get("name") == model]
        if not matches:
            status = "standby"
        elif len(matches) != 1 or (digest and matches[0].get("digest") not in
                                    (digest, "sha256:" + digest)):
            status = "mismatch"
        else:
            status = "ready"
    except (OSError, TimeoutError, http.client.HTTPException) as exc:
        status = "unreachable"
        logger.debug("Brain %s health unreachable (%s)", name, type(exc).__name__)
    except Exception as exc:
        logger.warning("Brain %s health unavailable (%s)", name, type(exc).__name__)
    finally:
        if conn is not None:
            conn.close()
    return {"model": model, "status": status, "checked_at": int(time.time())}


class BrainHealth:
    """Cache health independently so a slow Mac never blocks the kiosk API."""

    def __init__(self):
        self._lock = threading.Lock()
        self._rows = {}
        self._stop = threading.Event()
        self._threads = []

    def start(self):
        for spec in MODELS:
            thread = threading.Thread(target=self._poll, args=(spec,), daemon=True)
            self._threads.append(thread)
            thread.start()

    def _poll(self, spec):
        while not self._stop.is_set():
            try:
                result = probe(spec)
                with self._lock:
                    self._rows[spec[0]] = result
            except Exception as exc:
                logger.warning("Brain health poll failed (%s)", type(exc).__name__)
            self._stop.wait(5)

    def snapshot(self):
        now = int(time.time())
        with self._lock:
            rows = {key: dict(value) for key, value in self._rows.items()}
        for key, _, model, _ in MODELS:
            row = rows.get(key)
            if not row or not 0 <= now - row["checked_at"] <= 20:
                rows[key] = {"model": model, "status": "unknown", "checked_at": None}
        return {"schema": "penny-brain-health/v1", "sampled_at": now, **rows}

    def stop(self):
        self._stop.set()
