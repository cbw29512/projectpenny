"""Versioned authenticated mentor envelopes; no network or execution authority."""
import hashlib
import hmac
import json
import logging
from uuid import UUID

from .mentor_contract import valid_assignment, quarantine

logger = logging.getLogger(__name__)
VERSION = "penny-mentor-wire-v1"
MAX_BYTES = 8192


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),
                      ensure_ascii=True,allow_nan=False).encode("ascii")


def _unique(pairs):
    value={}
    for key,item in pairs:
        if key in value:
            raise ValueError("duplicate field")
        value[key]=item
    return value


def _key(key):
    if type(key) is not bytes or len(key)!=32:
        raise ValueError("invalid dedicated mentor key")


def _nonce(value):
    return type(value) is str and UUID(value).int!=0 and str(UUID(value))==value


def _seal(key,kind,payload):
    _key(key)
    body={"version":VERSION,"kind":kind,"payload":payload}
    tag=hmac.new(key,canonical(body),hashlib.sha256).hexdigest()
    packet=canonical(dict(body,mac=tag))
    if len(packet)>MAX_BYTES:
        raise ValueError("oversized mentor envelope")
    return packet


def _open(key,kind,packet):
    _key(key)
    if type(packet) is not bytes or not 1<=len(packet)<=MAX_BYTES:
        raise ValueError("invalid mentor envelope size")
    body=json.loads(packet.decode("ascii"),object_pairs_hook=_unique)
    if (type(body) is not dict or set(body)!={"version","kind","payload","mac"}
            or body["version"]!=VERSION or body["kind"]!=kind
            or type(body["mac"]) is not str or len(body["mac"])!=64):
        raise ValueError("invalid mentor envelope")
    tag=body.pop("mac")
    expected=hmac.new(key,canonical(body),hashlib.sha256).hexdigest()
    if not tag.isascii() or not hmac.compare_digest(tag,expected):
        raise ValueError("invalid mentor authentication")
    return body["payload"]


def _request_valid(payload,now):
    return (type(payload) is dict and set(payload)=={"assignment","nonce","deadline"}
            and valid_assignment(payload["assignment"]) and _nonce(payload["nonce"])
            and type(now) is int and now>=0 and type(payload["deadline"]) is int
            and now<payload["deadline"]<=now+3600)


def seal_request(key,assignment,nonce,deadline,*,now):
    """Call only with a freshly reserved trusted local assignment."""
    try:
        payload={"assignment":assignment,"nonce":nonce,"deadline":deadline}
        if not _request_valid(payload,now):
            raise ValueError("invalid mentor request")
        return _seal(key,"request",payload)
    except Exception as exc:
        logger.error("Mentor request refused (%s)",type(exc).__name__)
        raise


def open_request(key,packet,*,now):
    """Authentication alone is not permission to execute; remote dedup is required."""
    try:
        payload=_open(key,"request",packet)
        return payload if _request_valid(payload,now) else None
    except (ValueError,TypeError,KeyError,RecursionError) as exc:
        logger.warning("Mentor request rejected (%s)",type(exc).__name__)
        return None


def seal_response(key,request,response,*,now):
    """A trusted remote adapter, not the model, signs a correlated result."""
    try:
        if not _request_valid(request,now) or quarantine(request["assignment"],response) is None:
            raise ValueError("invalid mentor response")
        return _seal(key,"response",{"request_sha256":hashlib.sha256(canonical(request)).hexdigest(),
                                    "response":response})
    except Exception as exc:
        logger.error("Mentor response refused (%s)",type(exc).__name__)
        raise


def open_response(key,request,packet,*,now):
    """Reject wrong direction, tampering, stale results and cross-job replay."""
    try:
        if not _request_valid(request,now):
            return None
        payload=_open(key,"response",packet)
        if (type(payload) is not dict or set(payload)!={"request_sha256","response"}
                or payload["request_sha256"]!=hashlib.sha256(canonical(request)).hexdigest()):
            return None
        response=payload["response"]
        return response if quarantine(request["assignment"],response) is not None else None
    except (ValueError,TypeError,KeyError,RecursionError) as exc:
        logger.warning("Mentor response rejected (%s)",type(exc).__name__)
        return None
