"""Read-only Printify discovery. No model credentials, orders, uploads or writes."""
import json
import logging
import re
from urllib.request import Request, build_opener, HTTPRedirectHandler

logger = logging.getLogger(__name__)
BASE = "https://api.printify.com/v1"
MAX_BYTES = 4 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward a bearer token to a redirect destination.
        return None


def _get(token, path):
    """Internal fixed-route transport. Never log response bodies or credentials."""
    if (type(token) is not str or not 1 <= len(token) <= 4096
            or any(not 33 <= ord(c) <= 126 for c in token)):
        raise ValueError("invalid private token")
    req = Request(BASE + path, method="GET", headers={
        "Authorization": "Bearer " + token,
        "User-Agent": "Penny-Shop-Discovery/1.0",
        "Accept": "application/json",
    })
    with build_opener(NoRedirect()).open(req, timeout=10) as response:
        if response.status != 200:
            raise ValueError("unexpected response status")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("response too large")
    return json.loads(raw)


def _rows(raw, *, channel=False):
    """Project only ID, title, and optionally sales channel; discard other fields."""
    if type(raw) is not list or len(raw) > 10000:
        raise ValueError("invalid discovery response")
    rows = []
    seen = set()
    for item in raw:
        if type(item) is not dict or type(item.get("id")) is not int or item["id"] <= 0:
            raise ValueError("invalid provider ID")
        title = item.get("title")
        if (type(title) is not str or not 1 <= len(title) <= 300
                or any(ord(c) < 32 for c in title) or item["id"] in seen):
            raise ValueError("invalid provider title or duplicate ID")
        seen.add(item["id"])
        row = {"id": item["id"], "title": title}
        if channel:
            value = item.get("sales_channel")
            if type(value) is not str or not 1 <= len(value) <= 100:
                raise ValueError("invalid sales channel")
            row["sales_channel"] = value
        rows.append(row)
    return rows


def discover_shops(token):
    try:
        return _rows(_get(token, "/shops.json"), channel=True)
    except Exception as exc:
        logger.error("Printify shop discovery refused (%s)", type(exc).__name__)
        raise RuntimeError("Printify shop discovery unavailable") from None


def discover_stickers(token):
    try:
        rows = _rows(_get(token, "/catalog/blueprints.json"))
        return [row for row in rows if "sticker" in row["title"].casefold()]
    except Exception as exc:
        logger.error("Printify catalog discovery refused (%s)", type(exc).__name__)
        raise RuntimeError("Printify catalog discovery unavailable") from None

# Candidate discovery only: titles are not proof of product suitability,
# pricing, available providers, print areas, or authorization to sell.
MERCH_PATTERNS = {
    "mug": re.compile(r"\bmugs?\b", re.I),
    "shirt": re.compile(r"\b(?:t[- ]?shirts?|tees?)\b", re.I),
    "hoodie": re.compile(r"\b(?:hoodies?|hooded sweatshirt)\b", re.I),
    "sticker": re.compile(r"\bstickers?\b", re.I),
}


def discover_merchandise(token):
    """Fetch one catalog and return candidates grouped by launch product."""
    try:
        rows = _rows(_get(token, "/catalog/blueprints.json"))
        return {
            kind: [row.copy() for row in rows if pattern.search(row["title"])]
            for kind, pattern in MERCH_PATTERNS.items()
        }
    except Exception as exc:
        logger.error("Printify merchandise discovery refused (%s)", type(exc).__name__)
        raise RuntimeError("Printify merchandise discovery unavailable") from None
