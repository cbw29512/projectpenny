"""Trusted local receipt recording and uncertainty containment; no live transport."""
import logging
from hashlib import sha256

from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .mentor_contract import quarantine
from .mentor_queue_state import permitted, valid_key, event, sweep, lookup, receipt

logger = logging.getLogger(__name__)


def record(dsn,key,*,reviewer_id,nonce,response,confirmed=False):
    """Record a reviewed synthetic/local receipt, not remote authentication.

    A future transport must separately verify the remote identity and exact
    assignment/nonce. Advice is never executable or approved memory.
    """
    try:
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or not _valid_id(nonce)):
            return receipt("denied")
        with locked(dsn) as (conn,_,now):
            sweep(conn,now)
            row=lookup(conn,key,reviewer_id)
            if not row or row["nonce"]!=nonce:
                return receipt("not_found")
            advice=quarantine(row["request"],response)
            if row["phase"]=="completed":
                return receipt("completed" if advice==row["advice"] else
                    "receipt_conflict",key,replayed=True)
            if row["phase"]!="reserved":
                return receipt(row["phase"],key)
            # A malformed response does not establish remote completion.
            if advice is None:
                event(conn,key,3,"uncertain",now,nonce)
                return receipt("uncertain",key)
            event(conn,key,3,"completed",now,nonce,advice=advice)
            return receipt("completed",key,replayed=False)
    except Exception as exc:
        logger.error("Mentor receipt failed (%s)",type(exc).__name__)
        raise


def mark_uncertain(dsn,key,*,reviewer_id,nonce,confirmed=False):
    """Connection loss or process failure must never trigger a fresh dispatch."""
    try:
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or not _valid_id(nonce)):
            return receipt("denied")
        with locked(dsn) as (conn,_,now):
            sweep(conn,now)
            row=lookup(conn,key,reviewer_id)
            if not row or row["nonce"]!=nonce:
                return receipt("not_found")
            if row["phase"]=="reserved":
                event(conn,key,3,"uncertain",now,nonce)
                return receipt("uncertain",key)
            return receipt(row["phase"],key,replayed=True)
    except Exception as exc:
        logger.error("Mentor uncertainty recording failed (%s)",type(exc).__name__)
        raise


def close_uncertain(dsn,key,*,reviewer_id,nonce,evidence,confirmed=False):
    """Maker attests remote work ended, using separately inspected evidence.

    Digest binds supplied bytes, not their truth. Never repeat this assignment,
    release an uncertain slot on timeout alone, or accept model attestation.
    """
    try:
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or not _valid_id(nonce) or type(evidence) is not bytes
                or not 1<=len(evidence)<=65536):
            return receipt("denied")
        digest=sha256(evidence).hexdigest()
        with locked(dsn) as (conn,_,now):
            sweep(conn,now)
            row=lookup(conn,key,reviewer_id)
            if not row or row["nonce"]!=nonce:
                return receipt("not_found")
            if row["phase"]=="canceled":
                return receipt("canceled" if row["evidence_sha256"]==digest else
                    "receipt_conflict",key,replayed=True)
            if row["phase"]!="uncertain":
                return receipt(row["phase"],key)
            event(conn,key,4,"canceled",now,nonce,evidence=digest)
            return receipt("canceled",key,replayed=False)
    except Exception as exc:
        logger.error("Mentor reconciliation failed (%s)",type(exc).__name__)
        raise
