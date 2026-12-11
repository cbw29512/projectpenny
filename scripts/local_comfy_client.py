"""Owner-only local ComfyUI transport; no cloud nodes or service mutation."""
import json
import logging
import time
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from uuid import UUID

logger = logging.getLogger(__name__)
BASE = "http://127.0.0.1:8188"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Local ComfyUI redirect refused")


def request(path, data=None, *, binary=False):
    try:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Invalid local API path")
        payload = None if data is None else json.dumps(data).encode()
        req = Request(BASE + path, data=payload,
                      headers={"Content-Type": "application/json"})
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(req, timeout=30) as response:
            raw = response.read(32 * 1024 * 1024 + 1)
        if len(raw) > 32 * 1024 * 1024:
            raise ValueError("Oversized local response")
        return raw if binary else json.loads(raw)
    except Exception:
        logger.exception("Local ComfyUI request failed: %s", path)
        raise


def render(graph):
    try:
        result = request("/prompt", {"prompt": graph})
        if result.get("node_errors"):
            raise ValueError("ComfyUI refused workflow")
        prompt_id = str(UUID(result["prompt_id"]))
        logger.info("Submitted local prompt %s", prompt_id)
        deadline = time.monotonic() + 3600
        while time.monotonic() < deadline:
            entry = request("/history/" + prompt_id).get(prompt_id)
            if entry:
                if entry.get("status", {}).get("status_str") != "success":
                    raise ValueError("ComfyUI prompt failed")
                images = entry["outputs"]["7"]["images"]
                if len(images) != 1 or images[0]["type"] != "output":
                    raise ValueError("Expected one generated output image")
                image = images[0]
                raw = request("/view?" + urlencode({
                    "filename": image["filename"], "subfolder": image["subfolder"],
                    "type": "output"}), binary=True)
                return prompt_id, raw
            time.sleep(3)
        raise TimeoutError("Prompt still outstanding; inspect queue before retrying")
    except Exception:
        logger.exception("Local generation stopped; no automatic resubmission")
        raise
