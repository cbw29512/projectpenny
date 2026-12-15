"""Bounded local visual observations, separate from native review authority."""
import base64
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
import logging
from pathlib import Path
import re

from penny.qc.ollama_transport import local_request, strict_json
from scripts.video_visual_criteria import CRITERIA
from scripts.video_project_direction import bounded_text
from scripts.visual_review_budget import review_with_budget

logger = logging.getLogger(__name__)
MODEL = "qwen3-vl:8b-instruct"
# Explicit private trial candidates; no automatic selection or cloud fallback.
CANDIDATE_MODELS = frozenset((MODEL, "penny:latest", "qwen4:35b-a3b", "gemma4:31b-it-q8_0"))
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


def model_preflight(expected_digest, request=local_request, *, model=MODEL, idle=True, resident_context=None):
    """Require an explicitly pinned installed model; do not pull or evict models."""
    try:
        if model not in CANDIDATE_MODELS:
            raise ValueError("Unapproved vision trial model")
        if not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
            raise ValueError("Full installed model digest required")
        tags = request("/api/tags", timeout=15, max_response_bytes=MAX_REPLY_BYTES)
        rows = [row for row in tags["models"] if row["name"] == model]
        if len(rows) != 1 or rows[0]["digest"] != expected_digest:
            raise ValueError("Approved local vision model is missing or changed")
        capabilities = rows[0].get("capabilities")
        # Standard Ollama tags may omit capabilities; show is read-only.
        if capabilities is None:
            capabilities = request("/api/show", {"model": model}, timeout=15,
                                   max_response_bytes=2 * 1024**2).get("capabilities")
        if type(capabilities) is not list or "vision" not in capabilities:
            raise ValueError("Approved local model lacks verified vision capability")
        resident = request("/api/ps", timeout=15, max_response_bytes=MAX_REPLY_BYTES)
        loaded = resident["models"]
        if resident_context is not None:
            # Explicit opt-in only for an already persistent matching runner.
            # The operator must hold all other inference users: /api/ps is
            # inventory, not a concurrency lock or active-request detector.
            if (type(resident_context) is not int or not 8192 <= resident_context <= 262144
                    or len(loaded) != 1 or loaded[0].get("name") != model
                    or loaded[0].get("digest") != expected_digest
                    or loaded[0].get("context_length") != resident_context):
                raise ValueError("Resident runner identity or context differs")
            expiry = datetime.fromisoformat(loaded[0]["expires_at"].replace("Z", "+00:00"))
            if expiry <= datetime.now(timezone.utc) + timedelta(days=3650):
                raise ValueError("Resident reuse requires an existing long-lived runner")
        elif (idle and loaded) or any(
                row["name"] != model or row.get("digest") != expected_digest for row in loaded):
            raise ValueError("Resident model present; use idle window or explicit matching resident reuse")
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


def parse_observation(reply, *, model=MODEL):
    try:
        if (reply.get("done") is not True or reply.get("done_reason") != "stop"
                or reply.get("model") != model or reply["message"].get("role") != "assistant"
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


def observe(brief, entry, digest, request=local_request, *, model=MODEL, resident_context=None,
            fast=False, record=None):
    try:
        if type(fast) is not bool or (fast and (model!="penny:latest" or resident_context is None)):
            raise ValueError("Fast trial requires explicit resident Penny")
        model_preflight(digest, request, model=model, resident_context=resident_context)
        images = [image_bytes(item) for item in entry["images"]]
        if not 1 <= len(images) <= 2:
            raise ValueError("Unsupported image count")
        context = {"project": brief["context"],
                   "image_order": [item["role"] for item in entry["images"]]}
        payload = {"model": model, "stream": False, "format": FORMAT,
                   "keep_alive": -1 if resident_context is not None else 0,
                   "options": {"temperature": 0, "num_ctx": resident_context or 8192,
                                                "num_predict": 4096},
                   "messages": [{"role": "system", "content": brief["instructions"]},
                                {"role": "user", "content": json.dumps(context,
                                    ensure_ascii=False, allow_nan=False), "images": images}]}
        return review_with_budget(payload,
            lambda body,timeout: request("/api/chat",body,timeout=timeout,max_response_bytes=MAX_REPLY_BYTES),
            lambda reply: parse_observation(reply,model=model),
            lambda: model_preflight(digest,request,model=model,idle=False,resident_context=resident_context),
            record,fast=fast)
    except Exception:
        logger.exception("Local visual observation failed; no verdict inferred")
        raise
