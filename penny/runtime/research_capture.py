"""Public source acquisition over the existing authenticated Research channel.

The trusted target allowlist and native capture plan must both authorize a
source. Neither model output nor the network reply supplies authority.
"""
import base64
from hashlib import sha256
import logging
from secrets import token_hex

from penny.qc.common import canonical_bytes, canonical_sha256, digest, exact_object, integer, text
from penny.runtime.public_source_capture import capture_source, extract_text, source_url, MAX_BYTES
from penny.runtime.research_wire import decode_frame

logger = logging.getLogger(__name__)
REQUEST = "penny.research-capture-request/v1"
RESPONSE = "penny.research-capture-response/v1"
REQUEST_LIMIT = 4096
RESPONSE_LIMIT = 4*((MAX_BYTES+2)//3)+4096


def parse_allowlist(row):
    """Root-provisioned exact URLs; never accept a model-selected destination."""
    try:
        exact_object(row, ("sources",), "Research capture allowlist")
        if type(row["sources"]) is not list or not 1 <= len(row["sources"]) <= 12:
            raise ValueError("Missing bounded source allowlist")
        pairs = []
        for entry in row["sources"]:
            exact_object(entry, ("source_id", "url"), "Allowed source")
            sid = text(entry["source_id"], "source ID", 80, r"[A-Za-z0-9_.-]+")
            source_url(entry["url"])
            pairs.append((sid, entry["url"]))
        if len(set(pairs)) != len(pairs):
            raise ValueError("Duplicate allowed source")
        return frozenset(pairs)
    except Exception as exc:
        logger.warning("Research source allowlist refused (%s)", type(exc).__name__)
        raise


def validate_request(request):
    exact_object(request, ("schema", "request_id", "source_id", "url"), "Capture request")
    if request["schema"] != REQUEST:
        raise ValueError("Unknown Research capture schema")
    digest(request["request_id"], "Capture request ID")
    text(request["source_id"], "source ID", 80, r"[A-Za-z0-9_.-]+")
    source_url(request["url"])
    return request


def capture_frame(request, allowed, *, capture=capture_source):
    """Reuse existing TLS retrieval; no arbitrary fetch or model call."""
    try:
        validate_request(request)
        pair = (request["source_id"], request["url"])
        if type(allowed) is not frozenset or pair not in allowed:
            raise ValueError("Source not approved on Research target")
        snapshot, media, body = capture(*pair)
        if (type(body) is not bytes or not 0 < len(body) <= MAX_BYTES
                or snapshot["source_id"] != pair[0] or snapshot["url"] != pair[1]
                or extract_text(body, media) != snapshot["content"]):
            raise ValueError("Research capture bytes differ")
        response = canonical_bytes({"schema": RESPONSE,
            "request_sha256": canonical_sha256(request), "captured_at": snapshot["captured_at"],
            "media": media, "raw_sha256": sha256(body).hexdigest(),
            "raw_base64": base64.b64encode(body).decode("ascii")})
        if len(response) > RESPONSE_LIMIT:
            raise ValueError("Research capture reply exceeds bound")
        return response
    except Exception as exc:
        logger.warning("Research source capture refused (%s)", type(exc).__name__)
        raise


def retrieve(source_id, url, *, send):
    """Recompute the snapshot from exact raw bytes on the trusted gateway."""
    try:
        request = validate_request({"schema": REQUEST, "request_id": token_hex(32),
                                    "source_id": source_id, "url": url})
        raw = canonical_bytes(request)
        if len(raw) > REQUEST_LIMIT:
            raise ValueError("Capture request exceeds wire budget")
        reply = decode_frame(send(raw, max_response_bytes=RESPONSE_LIMIT, timeout=45),
                             RESPONSE_LIMIT)
        exact_object(reply, ("schema", "request_sha256", "captured_at", "media",
                             "raw_sha256", "raw_base64"), "Capture response")
        if reply["schema"] != RESPONSE or reply["request_sha256"] != canonical_sha256(request):
            raise ValueError("Capture response does not bind this request")
        body = base64.b64decode(reply["raw_base64"], validate=True)
        if (not 0 < len(body) <= MAX_BYTES
                or sha256(body).hexdigest() != digest(reply["raw_sha256"], "Raw source digest")):
            raise ValueError("Returned source bytes differ")
        content = extract_text(body, reply["media"])
        snapshot = {"source_id": source_id, "url": url,
                    "captured_at": integer(reply["captured_at"], "Source capture time"),
                    "sha256": sha256(content.encode("utf-8")).hexdigest(), "content": content}
        return snapshot, reply["media"], body
    except Exception as exc:
        logger.warning("Research capture exchange failed (%s)", type(exc).__name__)
        raise
