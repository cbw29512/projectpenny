"""Bounded, loopback-only Ollama transport for the QC adapter."""
import json
import logging
import urllib.request

logger = logging.getLogger(__name__)
BASE = "http://127.0.0.1:11434"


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


def local_request(path, payload, *, timeout, max_response_bytes):
    """Only native resident-model inspection and nonstreaming chat are allowed."""
    try:
        if path not in ("/api/ps", "/api/chat"):
            raise ValueError("Disallowed Ollama route")
        if (path == "/api/ps" and payload is not None
                or path == "/api/chat" and type(payload) is not dict):
            raise ValueError("Invalid Ollama request method")
        data = None if payload is None else json.dumps(
            payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        req = urllib.request.Request(BASE + path, data=data,
                                     headers={"Content-Type": "application/json"})
        # Ignore environment proxies; do not allow a redirect outside loopback.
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
