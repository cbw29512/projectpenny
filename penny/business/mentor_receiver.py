"""Trusted receiver reservation and signed receipt staging; no model execution."""
from hashlib import sha256
import logging

from .mentor_wire import canonical, open_request, seal_response
from .mentor_receiver_store import MAX_RECORDS, transaction

logger = logging.getLogger(__name__)


def _identity(request):
    return (request["assignment"]["assignment_id"],request["nonce"],
            sha256(canonical(request)).hexdigest())


def receive(directory,key,packet,*,now):
    """Return work exactly once; replay returns stored reply or no executable work."""
    try:
        request=open_request(key,packet,now=now)
        if request is None:
            return {"status":"rejected"}
        assignment,nonce,digest=_identity(request)
        with transaction(directory) as conn:
            row=conn.execute("""SELECT * FROM assignment WHERE assignment_id=?
                OR nonce=?""",(assignment,nonce)).fetchall()
            if row:
                if len(row)!=1 or (row[0]["assignment_id"],row[0]["nonce"],
                        row[0]["request_sha256"])!=(assignment,nonce,digest):
                    return {"status":"conflict"}
                if row[0]["phase"]=="completed":
                    return {"status":"completed","reply":row[0]["reply"]}
                return {"status":row[0]["phase"]}
            if conn.execute("""SELECT 1 FROM assignment WHERE phase IN
                ('reserved','uncertain') LIMIT 1""").fetchone():
                return {"status":"busy"}
            if conn.execute("SELECT count(*) FROM assignment").fetchone()[0]>=MAX_RECORDS:
                return {"status":"capacity"}
            conn.execute("""INSERT INTO assignment
                (assignment_id,nonce,request_sha256,deadline,reserved_at,phase)
                VALUES (?,?,?,?,?,'reserved')""",
                (assignment,nonce,digest,request["deadline"],now))
            # Only after context exit commits may trusted code start work.
            return {"status":"accepted","request":request}
    except Exception as exc:
        logger.error("Receiver admission failed (%s)",type(exc).__name__)
        return {"status":"unavailable"}


def finish(directory,key,packet,response,*,now):
    """Commit signed advice before handing it back; invalid or late work stays held.

    A trusted adapter must call with its original authenticated request packet.
    Neither a model nor a public caller may invoke this function directly.
    """
    try:
        request=open_request(key,packet,now=now)
        if request is None:
            return {"status":"rejected"}
        assignment,nonce,digest=_identity(request)
        with transaction(directory) as conn:
            row=conn.execute("SELECT * FROM assignment WHERE assignment_id=?",
                             (assignment,)).fetchone()
            if not row or (row["nonce"],row["request_sha256"])!=(nonce,digest):
                return {"status":"conflict"}
            if row["phase"] in ("uncertain","closed"):
                return {"status":row["phase"]}
            try:
                reply=seal_response(key,request,response,now=now)
            except (ValueError,TypeError,KeyError,RecursionError):
                if row["phase"]=="reserved":
                    conn.execute("UPDATE assignment SET phase='uncertain' WHERE assignment_id=?",
                                 (assignment,))
                    return {"status":"uncertain"}
                return {"status":"conflict"}
            if row["phase"]=="completed":
                return ({"status":"completed","reply":row["reply"]}
                        if row["reply"]==reply else {"status":"conflict"})
            conn.execute("""UPDATE assignment SET phase='completed',reply=?
                WHERE assignment_id=? AND phase='reserved'""",(reply,assignment))
            return {"status":"completed","reply":reply}
    except Exception as exc:
        logger.error("Receiver completion failed (%s)",type(exc).__name__)
        return {"status":"unavailable"}


def recover_expired(directory,*,now):
    """Expired reservations become uncertain, never automatically redispatched."""
    try:
        if type(now) is not int or now<0:
            raise ValueError("invalid receiver clock")
        with transaction(directory) as conn:
            return conn.execute("""UPDATE assignment SET phase='uncertain'
                WHERE phase='reserved' AND deadline<=?""",(now,)).rowcount
    except Exception as exc:
        logger.error("Receiver recovery failed (%s)",type(exc).__name__)
        return None


def close_uncertain(directory,assignment,nonce,evidence,*,confirmed=False):
    """Trusted local operator only; independently verify all remote work ended.

    The digest binds inspected evidence bytes, not truth. Closure permanently
    retires this assignment and nonce, without any new dispatch authority.
    """
    try:
        if (confirmed is not True or type(assignment) is not str
                or type(nonce) is not str or type(evidence) is not bytes
                or not 1<=len(evidence)<=65536):
            return {"status":"denied"}
        digest=sha256(evidence).hexdigest()
        with transaction(directory) as conn:
            row=conn.execute("SELECT * FROM assignment WHERE assignment_id=?",
                             (assignment,)).fetchone()
            if not row or row["nonce"]!=nonce:
                return {"status":"conflict"}
            if row["phase"]=="closed":
                return {"status":"closed" if row["closure_sha256"]==digest else "conflict"}
            if row["phase"]!="uncertain":
                return {"status":row["phase"]}
            conn.execute("""UPDATE assignment SET phase='closed',closure_sha256=?
                WHERE assignment_id=? AND phase='uncertain'""",(digest,assignment))
            return {"status":"closed"}
    except Exception as exc:
        logger.error("Receiver closure failed (%s)",type(exc).__name__)
        return {"status":"unavailable"}
