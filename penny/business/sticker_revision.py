"""Evidence-bound sticker revisions; no automatic approval or public commands."""
import json
import logging
import re
from hashlib import sha256

from penny.guardian.policy import authorize
from penny.guardian.state import Actor,Capability
from penny.memory.evidence import fingerprint
from penny.memory.review import _valid_id,_valid_ref
from penny.scheduler.storage_db import locked
from penny.scheduler.storage_state import Receipt
from .revision import _basis
from .sticker_review_state import read_locked
from .sticker_workshop import PROMPT
from .store import _text
from .workshop_admission import _submit_locked

logger=logging.getLogger(__name__)


def submit_revision(dsn,preview_id,*,expected_basis_sha256,brief,reviewer_id,
                    evidence_ref,evidence,confirmed=False):
    try:
        decision=authorize(Actor.ADMIN,Capability.REQUEST_WORKSHOP)
        if (confirmed is not True or not decision.allowed
                or not authorize(Actor.ADMIN,Capability.REVIEW_SUGGESTION).allowed):
            return Receipt("denied")
        if (not _valid_id(preview_id) or not _valid_id(reviewer_id)
                or not _valid_ref(evidence_ref) or not _text(brief,400)
                or type(expected_basis_sha256) is not str
                or not re.fullmatch(r"[a-f0-9]{64}",expected_basis_sha256)):
            raise ValueError("invalid sticker revision review")
        mark=fingerprint(preview_id,evidence)
        brief_hash=sha256(brief.encode()).hexdigest()
        with locked(dsn) as (conn,control,now):
            prior=conn.execute("SELECT * FROM sticker_revision WHERE preview_id=%s",
                               (preview_id,)).fetchone()
            fields=("basis_sha256","brief_sha256","reviewer_id","evidence_ref",
                    "evidence_sha256","evidence_size")
            values=(expected_basis_sha256,brief_hash,reviewer_id,evidence_ref,
                    mark.digest,mark.byte_count)
            if prior:
                if tuple(prior[k] for k in fields)!=values:
                    return Receipt("idempotency_conflict")
                return Receipt("accept",prior["task_id"],True)
            result=_basis(conn,preview_id,now)
            if result is None or result[2]!=expected_basis_sha256:
                return Receipt("feedback_unavailable")
            parent,_,digest=result
            artifact=read_locked(conn,parent["task_id"],now)
            if (not artifact or artifact["status"]!="private_prototype"
                    or artifact["artifact"]["content_sha256"]!=parent["artifact_sha256"]):
                return Receipt("feedback_unavailable")
            raw=conn.execute("SELECT result FROM task_outcome WHERE task_id=%s",
                             (parent["task_id"],)).fetchone()["result"]
            # The verified raw specification is compact and contains no SVG.
            # Only a reviewed brief enters the model, not individual votes.
            prompt=PROMPT+json.dumps({"prior_design":json.loads(raw),
                "reviewed_improvement":brief},ensure_ascii=True,separators=(",",":"))
            if len(prompt)>2000:
                return Receipt("brief_too_large")
            key="workshop:"+str(parent["opportunity_id"])+":sticker:revision:"+str(preview_id)
            receipt=_submit_locked(conn,control,now,parent["opportunity_id"],key,
                                   reviewer_id,decision,reviewed_prompt=prompt)
            if receipt.status=="accept":
                if receipt.replayed:
                    raise RuntimeError("unlinked sticker revision")
                conn.execute("""INSERT INTO sticker_revision
                    (task_id,parent_task_id,preview_id,parent_sha256,basis_sha256,
                     brief_sha256,reviewer_id,evidence_ref,evidence_sha256,
                     evidence_size,requested_at,policy_version)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (receipt.task_id,parent["task_id"],preview_id,
                     parent["artifact_sha256"],digest,brief_hash,reviewer_id,
                     evidence_ref,mark.digest,mark.byte_count,now,decision.policy_version))
            return receipt
    except Exception as exc:
        logger.error("Sticker revision refused (%s)",type(exc).__name__)
        raise
