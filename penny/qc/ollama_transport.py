"""Bounded, loopback-only Ollama transport for the QC adapter."""
import json
import logging
import urllib.request

logger = logging.getLogger(__name__)
BASE = "http://127.0.0.1:11434"
GET_PATHS = frozenset(("/api/ps", "/api/tags"))
POST_PATHS = frozenset(("/api/chat", "/api/show"))
ALLOWED_PATHS = GET_PATHS | POST_PATHS


def unique_object(pairs):
    """Reject ambiguous JSON instead of silently accepting duplicate keys."""
    row = {}
    for key, value in pairs:
        if key in row:
            raise ValueError("Duplicate JSON field")
        row[key] = value
    return row


def strict_json(value):
    def reject_constant(_):
        raise ValueError("Non-finite JSON constant")

    return json.loads(value, object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Ollama redirects are forbidden")


def local_request(path, payload=None, *, timeout, max_response_bytes):
    """Allow only resident-model inspection and nonstreaming chat."""
    try:
        if path not in ALLOWED_PATHS:
            raise ValueError("Disallowed Ollama route")
        if (type(timeout) not in (int, float) or timeout <= 0
                or type(max_response_bytes) is not int or max_response_bytes <= 0):
            raise ValueError("Invalid Ollama transport limits")
        if ((path in GET_PATHS and payload is not None)
                or (path in POST_PATHS and type(payload) is not dict)):
            raise ValueError("Invalid Ollama request method")
        # Model metadata is read-only. No pull, create or delete route is allowed.
        if path == "/api/show" and (set(payload) != {"model"}
                or type(payload["model"]) is not str or not payload["model"].strip()
                or len(payload["model"]) > 256):
            raise ValueError("Invalid local model metadata request")
        data = None if payload is None else json.dumps(
            payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        req = urllib.request.Request(BASE + path, data=data,
                                     headers={"Content-Type": "application/json"})
        # Ignore environment proxies and refuse redirects outside loopback.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open(req, timeout=timeout) as response:
            if response.status != 200:
                raise ValueError("Unexpected Ollama HTTP status")
            body = response.read(max_response_bytes + 1)
        if len(body) > max_response_bytes:
            raise ValueError("Ollama reply exceeds byte limit")
        result = strict_json(body)
        if type(result) is not dict:
            raise ValueError("Ollama reply is not an object")
        return result
    except Exception as exc:
        logger.warning("QC Ollama transport failed (%s)", type(exc).__name__)
        raise
