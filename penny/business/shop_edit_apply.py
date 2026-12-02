"""Apply only a successful, provenance-bound private model decision."""
import json
import logging
from hashlib import sha256

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from penny.scheduler.rest_gate import rest_closed
from .draft_parse import _unique
from .shop_edit_authority import active_locked
from .sticker_listing import ListingEdit, save_locked, receipt

logger = logging.getLogger(__name__)


def parse_edit(raw):
    try:
        if type(raw) is not str or len(raw)>4000:
            return None
        data = json.loads(raw, object_pairs_hook=_unique)
        if type(data) is not dict or set(data) != {
                "title", "description", "featured", "display_order"}:
            return None
        edit = ListingEdit(**data)
        return edit if edit.valid() else None
    except (ValueError, TypeError, RecursionError):
        return None


def apply_edit(dsn, work_id):
    """No caller-provided edit, price, reviewer, target or raw model output."""
    try:
        decision = authorize(Actor.ADMIN, Capability.REVIEW_PRODUCT_CATALOG)
        if not decision.allowed or not _valid_id(work_id):
            return {"status": "denied"}
        with locked(dsn) as (conn, control, now):
            row = conn.execute("""SELECT s.*, w.state, o.status AS outcome_status,
                o.result, o.finished_at FROM shop_edit_task s
                JOIN work_task w ON w.id=s.work_id
                LEFT JOIN task_outcome o ON o.task_id=w.id
                WHERE s.work_id=%s AND w.member_id IS NULL
                AND starts_with(w.idempotency_key,'shop-edit:')""", (work_id,)).fetchone()
            if not row or row["state"]!="succeeded" or row["outcome_status"]!="succeeded":
                return {"status": "outcome_unavailable"}
            digest = sha256(row["result"].encode()).hexdigest()
            old = conn.execute("SELECT * FROM shop_edit_applied WHERE work_id=%s",
                               (work_id,)).fetchone()
            if old:
                if old["result_sha256"] != digest or old["task_id"] != row["task_id"]:
                    raise RuntimeError("applied shop edit integrity mismatch")
                return receipt(old["version"], True)
            permit = active_locked(conn, row["task_id"], now)
            if (not permit or permit["permit_id"] != row["permit_id"]
                    or permit["reviewer_id"] != row["reviewer_id"]
                    or row["finished_at"] >= row["permit_expires_at"]):
                return {"status": "permit_required"}
            gate = conn.execute("""SELECT enabled,uncertain,cycle_token
                FROM inference_runtime WHERE singleton""").fetchone()
            if (control["paused"] or rest_closed(control, now) or not gate
                    or not gate["enabled"] or gate["uncertain"] or gate["cycle_token"]):
                return {"status": "blocked"}
            edit = parse_edit(row["result"])
            if edit is None:
                return {"status": "invalid_model_output"}
            version = row["expected_version"]+1
            fields = ("task_id", "version", "content_sha256", "title", "description",
                      "featured", "display_order", "reviewer_id")
            values = (row["task_id"], version, row["content_sha256"], edit.title,
                      edit.description, edit.featured, edit.display_order, row["reviewer_id"])
            result = save_locked(conn, control, now, task_id=row["task_id"],
                expected_version=row["expected_version"], content_sha256=row["content_sha256"],
                request_key=work_id, fields=fields, values=values,
                policy_version=decision.policy_version)
            if result["status"]=="saved_private_draft":
                if result["replayed"]:
                    raise RuntimeError("unlinked shop edit receipt")
                conn.execute("""INSERT INTO shop_edit_applied
                    (work_id,task_id,version,result_sha256,applied_at)
                    VALUES (%s,%s,%s,%s,%s)""",
                    (work_id, row["task_id"], version, digest, now))
            return result
    except Exception as exc:
        logger.error("Shop edit application refused (%s)", type(exc).__name__)
        raise
