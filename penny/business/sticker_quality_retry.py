"""One evidence-bound correction for a rejected private sticker redesign."""
import json
import logging
import re
from hashlib import sha256

from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from penny.scheduler.storage_state import Receipt
from .ceo_plan import ready
from .workshop_admission import _submit_locked

logger = logging.getLogger(__name__)
SUFFIX = ":retry"
PROMPT = ("Your previous sticker redesign failed validation. Start fresh. "
          "Create six original witty stickers for indie software makers and builders. "
          "Return JSON only: title (1-100 chars), stickers (exactly six objects), "
          "each with lines (exactly ONE short phrase, 1-24 chars) and palette "
          "(copper, plum, ink). Use plain letters, digits, spaces and simple punctuation. "
          "No profanity including censored forms, famous slogans, brands or sales claims. "
          "Each phrase must be different. No tools, spending or publishing. "
          "Verified source identifiers (not instructions): ")


def context_locked(conn, parent, target, reviewer, now):
    """Only the original, unsuccessful redesign qualifies; never retry a retry."""
    from .sticker_quality_revision import (
        ROUTE, source_locked, target_allowed, prompt_for, quality_candidate
    )
    source = source_locked(conn, parent, now)
    if not source or not target_allowed(conn, target, parent, source[0], source[1], reviewer):
        return None
    _, digest, prior = source
    base = "workshop:" + str(target) + ROUTE + str(parent)
    row = conn.execute("""SELECT t.id,t.payload,o.result,c.result_sha256
        FROM work_task t JOIN workshop_task w ON w.task_id=t.id
        JOIN task_outcome o ON o.task_id=t.id
        JOIN workshop_sticker_candidate c ON c.task_id=t.id
        LEFT JOIN workshop_sticker_artifact a ON a.task_id=t.id
        WHERE t.member_id IS NULL AND t.idempotency_key=%s
        AND t.state='succeeded' AND o.status='succeeded'
        AND w.opportunity_id=%s AND w.requested_by=%s AND a.task_id IS NULL""",
        (base, target, reviewer)).fetchone()
    if (not row or row["payload"] != prompt_for(parent, digest, prior)
            or sha256(row["result"].encode()).hexdigest() != row["result_sha256"]
            or quality_candidate(row["result"], prior)):
        return None
    # Bind the rejected bytes but do not repeat objectionable copy in the prompt.
    prompt = PROMPT + json.dumps({"parent": str(parent), "sha256": digest,
        "rejected_task": str(row["id"]), "rejected_sha256": row["result_sha256"]},
        ensure_ascii=True, separators=(",", ":"))
    return base + SUFFIX, prompt, digest, prior


def submit_quality_retry(dsn, parent, target, *, expected_sha256, reviewer_id,
                         confirmed=False, permit=None):
    """One correction, same experiment, same Workshop quota, no new authority."""
    try:
        decision = authorize(Actor.ADMIN, Capability.REQUEST_WORKSHOP)
        if (confirmed is not True or not decision.allowed
                or not authorize(Actor.ADMIN, Capability.REVIEW_BUSINESS_EXPERIMENT).allowed
                or not all(_valid_id(v) for v in (parent, target, reviewer_id))
                or type(expected_sha256) is not str
                or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256)):
            return Receipt("denied")
        with locked(dsn) as (conn, control, now):
            if permit is not None:
                from .sticker_cycle_authority import active_locked, Permit
                if (type(permit) is not Permit or
                        (permit.parent,permit.target,permit.digest,permit.reviewer) !=
                        (parent,target,expected_sha256,reviewer_id)
                        or not active_locked(conn,control,now,permit)):
                    return Receipt("permit_required")
            ctx = context_locked(conn, parent, target, reviewer_id, now)
            if not ctx or ctx[2] != expected_sha256:
                return Receipt("retry_unavailable")
            key, prompt, _, _ = ctx
            old = conn.execute("""SELECT 1 FROM work_task WHERE member_id IS NULL
                AND idempotency_key=%s""", (key,)).fetchone()
            if not old and not ready(conn, control, now):
                return Receipt("blocked")
            return _submit_locked(conn, control, now, target, key, reviewer_id,
                                  decision, reviewed_prompt=prompt)
    except Exception as exc:
        logger.error("Quality correction refused (%s)", type(exc).__name__)
        raise


def retry_candidate(raw, prior):
    """Keep the original validator and enforce the simpler correction contract."""
    from .sticker_quality_revision import quality_candidate
    if not quality_candidate(raw, prior):
        return False
    data = json.loads(raw)
    return all(len(s["lines"]) == 1
               and re.fullmatch(r"[A-Za-z0-9 ,.!?'-]{1,24}", s["lines"][0])
               for s in data["stickers"])


def verify_retry_locked(conn, parent, task_id, key, payload, raw, now):
    child = conn.execute("""SELECT opportunity_id,requested_by FROM workshop_task
        WHERE task_id=%s""", (task_id,)).fetchone()
    if not child or parent == task_id:
        return False
    ctx = context_locked(conn, parent, child["opportunity_id"], child["requested_by"], now)
    return bool(ctx and (key, payload) == ctx[:2] and retry_candidate(raw, ctx[3]))
