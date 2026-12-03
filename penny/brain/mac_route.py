"""Fixed private Mac route; no model-controlled host, tag or transport."""
import http.client
import json
import logging

logger = logging.getLogger(__name__)
MODEL = "qwen3.8:27b-q4_K_M"
DIGEST = "25b843619e944cd0ae6069f94ff4e5e26a16e109ccbc0a66a0f05979ed70098e"
MAX_TAG_BYTES = 262144


def verify_model():
    """Check exact installed tag and digest before sending private task data.

    A tag check is not atomic with inference; keep model administration
    separate and prohibit model replacement while this route is enabled.
    """
    conn = None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 21434, timeout=5)
        conn.request("GET", "/api/tags")
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Mac model inventory unavailable")
        raw = response.read(MAX_TAG_BYTES + 1)
        if len(raw) > MAX_TAG_BYTES:
            raise ValueError("Mac inventory too large")
        models = json.loads(raw)["models"]
        if type(models) is not list:
            raise ValueError("invalid Mac inventory")
        matches = [m for m in models if m.get("name") == MODEL]
        if len(matches) != 1 or matches[0].get("digest") not in (DIGEST, "sha256:" + DIGEST):
            raise ValueError("Mac model pin mismatch")
    except Exception as exc:
        logger.error("Mac route preflight refused (%s)", type(exc).__name__)
        raise
    finally:
        if conn is not None:
            conn.close()
