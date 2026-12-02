"""Request private failure/lesson candidates using the existing memory review route."""
import logging
from hashlib import sha256

from penny.guardian.policy import authorize
from penny.guardian.state import Actor,Capability
from penny.memory.state import REVIEW_PREFIX
from penny.scheduler.admit import submit_locked
from penny.scheduler.storage_db import locked,expire_waiting
from .mentor_queue_state import permitted,valid_key,receipt,gate_open
from .mentor_wire import canonical
from .mentor_learning_material import BASES,material_locked,learning_prompt

logger=logging.getLogger(__name__)


def request(dsn,key,basis,*,reviewer_id,confirmed=False):
    """One evidence-bound request per basis; no new scheduler or automatic approval."""
    try:
        if not permitted(reviewer_id,confirmed) or not valid_key(key) or basis not in BASES:
            return receipt("denied")
        with locked(dsn) as (conn,control,now):
            old=conn.execute("""SELECT * FROM mentor_learning_request
                WHERE assignment_id=%s AND basis=%s""",(key,basis)).fetchone()
            if old:
                if old["requested_by"]!=reviewer_id:
                    return receipt("denied")
                return receipt("queued",key,task_id=str(old["task_id"]),replayed=True)
            material=material_locked(conn,key,reviewer_id,basis)
            if not material:
                return receipt("evidence_unavailable",key)
            kind,facts=material
            text=learning_prompt(kind,facts)
            if len(text)>2000:
                return receipt("brief_too_large",key)
            if not gate_open(conn,control,now):
                return receipt("blocked",key)
            expire_waiting(conn,now)
            usage=conn.execute("""SELECT count(*) FILTER (WHERE t.submitted_at>%s) AS daily,
                count(*) FILTER (WHERE t.state IN ('queued','running')) AS active
                FROM mentor_learning_request l JOIN work_task t ON t.id=l.task_id""",
                (now-86400,)).fetchone()
            if usage["active"]:
                return receipt("learning_busy",key)
            if usage["daily"]>=3:
                return receipt("learning_quota",key)
            admission=submit_locked(conn,control,now,None,REVIEW_PREFIX+"mentor-"+key+"-"+basis,text)
            if admission.status!="accept":
                return receipt(admission.status,key)
            if admission.replayed:
                raise RuntimeError("unlinked mentor learning task")
            digest=sha256(canonical({"kind":kind,"facts":facts})).hexdigest()
            conn.execute("INSERT INTO mentor_learning_request VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (key,basis,kind,admission.task_id,digest,reviewer_id,now,
                 authorize(Actor.ADMIN,Capability.APPROVE_BUSINESS_MEMORY).policy_version))
            return receipt("queued",key,task_id=str(admission.task_id),replayed=False,
                           memory_approved=False)
    except Exception as exc:
        logger.error("Mentor learning request failed (%s)",type(exc).__name__)
        raise
