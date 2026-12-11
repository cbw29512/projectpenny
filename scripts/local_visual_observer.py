"""Bounded local visual observations, separate from native review authority."""
import base64
from hashlib import sha256
import json
import logging
from pathlib import Path
import re

from penny.qc.ollama_transport import local_request, strict_json
from scripts.video_visual_criteria import CRITERIA
from scripts.video_project_direction import bounded_text

logger = logging.getLogger(__name__)
MODEL = "qwen3-vl:8b-instruct"
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_REPLY_BYTES = 256 * 1024
TIMEOUT = 300
FINDING = {"type": "object", "additionalProperties": False,
           "required": ["status", "observation"],
           "properties": {"status": {"enum": ["pass", "fail", "blocked"]},
                          "observation": {"type": "string", "minLength": 1,
                                          "maxLength": 2000}}}
FORMAT = {"type": "object", "additionalProperties": False,
          "required": ["criteria", "correction"],
          "properties": {"criteria": {"type": "object", "additionalProperties": False,
                                      "required": list(CRITERIA),
                                      "properties": {key: FINDING for key in CRITERIA}},
                         "correction": {"type": "string", "maxLength": 2000}}}


def model_preflight(expected_digest, request=local_request):
    """Require an explicitly pinned installed model; do not pull or evict models."""
    try:
        if not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
            raise ValueError("Full installed model digest required")
        tags = request("/api/tags", timeout=15, max_response_bytes=MAX_REPLY_BYTES)
        rows = [row for row in tags["models"] if row["name"] == MODEL]
        if len(rows) != 1 or rows[0]["digest"] != expected_digest:
            raise ValueError("Approved local vision model is missing or changed")
        resident = request("/api/ps", timeout=15, max_response_bytes=MAX_REPLY_BYTES)
        if any(row["name"] != MODEL for row in resident["models"]):
            raise ValueError("Another model is resident; defer to existing resource admission")
        return expected_digest
    except Exception:
        logger.exception("Vision model preflight refused")
        raise


def image_bytes(entry):
    try:
        path = Path(entry["path"])
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unsafe review image")
        with path.open("rb") as src:
            raw = src.read(MAX_IMAGE_BYTES + 1)
        if len(raw) > MAX_IMAGE_BYTES or sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError("Image bytes changed or exceed visual transport limit")
        return base64.b64encode(raw).decode("ascii")
    except Exception:
        logger.exception("Review image transfer refused")
        raise


def parse_observation(reply):
    try:
        if (reply.get("done") is not True or reply.get("done_reason") != "stop"
                or reply.get("model") != MODEL or reply["message"].get("role") != "assistant"
                or reply["message"].get("tool_calls")):
            raise ValueError("Incomplete or unexpected vision response")
        raw = reply["message"]["content"]
        if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_REPLY_BYTES:
            raise ValueError("Invalid observation size")
        row = strict_json(raw)
        if type(row) is not dict or set(row) != {"criteria", "correction"}:
            raise ValueError("Invalid visual observation shape")
        checks = row["criteria"]
        if type(checks) is not dict or set(checks) != set(CRITERIA):
            raise ValueError("Incomplete visual observation coverage")
        for finding in checks.values():
            if (type(finding) is not dict or set(finding) != {"status", "observation"}
                    or finding["status"] not in ("pass", "fail", "blocked")):
                raise ValueError("Invalid visual finding")
            bounded_text(finding["observation"], "observation")
        correction = bounded_text(row["correction"], "correction", empty=True)
        states = {f["status"] for f in checks.values()}
        if ("fail" in states and not correction.strip()) or (states == {"pass"} and correction):
            raise ValueError("Correction inconsistent with findings")
        return row
    except Exception:
        logger.exception("Vision response rejected")
        raise


def observe(brief, entry, digest, request=local_request):
    try:
        model_preflight(digest, request)
        images = [image_bytes(item) for item in entry["images"]]
        if not 1 <= len(images) <= 2:
            raise ValueError("Unsupported image count")
        context = {"project": brief["context"],
                   "image_order": [item["role"] for item in entry["images"]]}
        payload = {"model": MODEL, "stream": False, "format": FORMAT,
                   "keep_alive": 0, "options": {"temperature": 0, "num_ctx": 8192,
                                                "num_predict": 4096},
                   "messages": [{"role": "system", "content": brief["instructions"]},
                                {"role": "user", "content": json.dumps(context,
                                    ensure_ascii=False, allow_nan=False), "images": images}]}
        response = request("/api/chat", payload, timeout=TIMEOUT,
                           max_response_bytes=MAX_REPLY_BYTES)
        result = parse_observation(response)
        model_preflight(digest, request)
        return result
    except Exception:
        logger.exception("Local visual observation failed; no verdict inferred")
        raise
