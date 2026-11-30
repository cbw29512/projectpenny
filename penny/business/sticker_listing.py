"""Versioned private merchandising edits, never a live listing mutation."""
import logging
from dataclasses import dataclass
import re

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .sticker_quality import _latest
from .sticker_review_state import read_locked
from .store import _text

logger = logging.getLogger(__name__)


def edit_signature(edit):
    """Ignore cosmetic whitespace when comparing private listing revisions."""
    return (" ".join(edit["title"].split()), " ".join(edit["description"].split()),
            edit["featured"], edit["display_order"])


@dataclass(frozen=True, slots=True)
class ListingEdit:
    title: str
    description: str
    featured: bool
    display_order: int

    def valid(self):
        return (_text(self.title, 120) and _text(self.description, 1000)
                and type(self.featured) is bool and type(self.display_order) is int
                and 0 <= self.display_order <= 999)


def save_draft(dsn, task_id, *, expected_version, content_sha256, request_key,
               edit, reviewer_id, confirmed=False):
    """Trusted local invocation; a later scoped executor may use this contract.

    Compare-and-swap prevents stale edits. A repeated request is only a
    receipt, not a new edit, even when a more recent version exists.
    """
    try:
        decision = authorize(Actor.ADMIN, Capability.REVIEW_PRODUCT_CATALOG)
        if confirmed is not True or not decision.allowed:
            return {"status": "denied"}
        if (not all(_valid_id(v) for v in (task_id, request_key, reviewer_id))
                or type(expected_version) is not int
                or not 0 <= expected_version < 10000
                or type(content_sha256) is not str
                or not re.fullmatch(r"[a-f0-9]{64}", content_sha256)
                or type(edit) is not ListingEdit or not edit.valid()):
            raise ValueError("invalid private listing edit")
        fields = ("task_id", "version", "content_sha256", "title", "description",
                  "featured", "display_order", "reviewer_id")
        values = (task_id, expected_version+1, content_sha256, edit.title,
                  edit.description, edit.featured, edit.display_order, reviewer_id)
        with locked(dsn) as (conn, control, now):
            return save_locked(conn, control, now, task_id=task_id,
                expected_version=expected_version, content_sha256=content_sha256,
                request_key=request_key, fields=fields, values=values,
                policy_version=decision.policy_version)
    except Exception as exc:
        logger.error("Private listing edit refused (%s)", type(exc).__name__)
        raise


def save_locked(conn, control, now, *, task_id, expected_version, content_sha256,
                request_key, fields, values, policy_version):
    """Trusted, validated callers only; scheduler lock must already be held."""
    old = conn.execute("SELECT * FROM sticker_listing_version WHERE request_key=%s",
                       (request_key,)).fetchone()
    if old:
        if tuple(old[k] for k in fields) != values:
            return {"status": "idempotency_conflict"}
        return receipt(old["version"], True)
    if control["paused"]:
        return {"status": "paused"}
    latest = conn.execute("""SELECT version,title,description,featured,display_order FROM sticker_listing_version
        WHERE task_id=%s ORDER BY version DESC LIMIT 1""", (task_id,)).fetchone()
    if (latest["version"] if latest else 0) != expected_version:
        return {"status": "version_conflict"}
    artifact = read_locked(conn, task_id, now)
    quality = _latest(conn, task_id)
    if (not artifact or artifact["status"] != "private_prototype"
            or artifact["artifact"]["content_sha256"] != content_sha256
            or (quality and quality["revoked"])):
        return {"status": "source_unavailable"}
    # Existing successful receipts replay above, including legacy no-op versions.
    # New requests must actually change the visible listing or merchandising state.
    if latest and edit_signature(latest) == edit_signature(dict(zip(fields, values))):
        return {"status": "no_change", "version": expected_version,
                "public_release_authorized": False, "commercial_release_authorized": False}
    conn.execute("""INSERT INTO sticker_listing_version
        (task_id,version,content_sha256,title,description,featured,
         display_order,reviewer_id,request_key,recorded_at,policy_version)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (*values, request_key, now, policy_version))
    return receipt(expected_version+1, False)

def receipt(version, replayed):
    return {"status": "saved_private_draft", "version": version,
            "replayed": replayed, "public_release_authorized": False,
            "commercial_release_authorized": False}
