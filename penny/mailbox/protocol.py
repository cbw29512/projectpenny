"""Strict wire schema and stable content identity; no I/O or authority."""
import hashlib
import json
import re
from uuid import UUID

VERSION = "penny-mailbox/v1"
FIELDS = {"protocol","message_id","kind","sender","recipient","reply_to","body"}
KINDS = {"handshake","acknowledgment","assignment","result","question","feedback"}
ROLES = {"mentor","penny","maker"}


def canonical(value):
    return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(",",":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def uuid_text(value):
    try:
        return type(value) is str and str(UUID(value)) == value and UUID(value).int != 0
    except (ValueError, TypeError, AttributeError):
        return False


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def validate(value):
    if type(value) is not dict or set(value) != FIELDS:
        raise ValueError("invalid message fields")
    if (value["protocol"] != VERSION or not uuid_text(value["message_id"])
            or value["kind"] not in KINDS or value["sender"] not in ROLES
            or value["recipient"] not in ROLES or value["sender"] == value["recipient"]
            or (value["reply_to"] is not None and not uuid_text(value["reply_to"]))):
        raise ValueError("invalid message identity")
    body = value["body"]
    if (type(body) is not str or not body.strip() or len(body) > 2000
            or "\x00" in body or len(canonical(value).encode()) > 4000):
        raise ValueError("invalid message size")
    return value


def parse(text):
    if type(text) is not str or len(text.encode()) > 16000:
        raise ValueError("invalid comment")
    # Require exactly one explicitly fenced JSON envelope; prose is not authority.
    blocks = re.findall(r"(?m)^\x60\x60\x60json[ \t]*\r?\n([\s\S]*?)\r?\n\x60\x60\x60[ \t]*$",text)
    if len(blocks) != 1:
        raise ValueError("expected one envelope")
    return validate(json.loads(blocks[0],object_pairs_hook=unique_pairs))


def wire(message):
    return "```json\n"+canonical(validate(message))+"\n```"


def assignment(message):
    return (message["kind"] == "assignment" and message["sender"] == "mentor"
            and message["recipient"] == "penny")
