"""Explicit local dispatch orchestration, not an installed or autonomous worker."""
import logging
from uuid import UUID

from penny.scheduler.storage_db import locked
from .mentor_queue import reserve
from .mentor_receipt import record, mark_uncertain
from .mentor_queue_state import (permitted, valid_key, lookup, gate_open,
    proposal_locked, sweep, receipt)

logger = logging.getLogger(__name__)


def _still_allowed(dsn,key,reviewer,nonce,assignment):
    # Recheck authority and evidence as close to external I/O as possible.
    # Never hold the scheduler transaction open during network/model work.
    with locked(dsn) as (conn,control,now):
        sweep(conn,now)
        row=lookup(conn,key,reviewer)
        if (not row or row["phase"]!="reserved" or row["nonce"]!=nonce
                or row["request"]!=assignment or row["deadline"]<=now+5
                or not permitted(reviewer,True) or not gate_open(conn,control,now)):
            return False
        current,_=proposal_locked(conn,row["parent_task_id"],
            row["experiment_id"],reviewer,now)
        return current==assignment


def dispatch(dsn,key,exchange_once,*,reviewer_id,confirmed=False):
    """Run one explicitly approved assignment via a trusted local transport.

    exchange_once must authenticate the exact reply, enforce bounded execution
    and never retry. It is NOT a user/model supplied callback. The production
    scoped DB and process supervisor are separate deployment requirements.
    """
    nonce=None
    try:
        if not permitted(reviewer_id,confirmed) or not valid_key(key) or not callable(exchange_once):
            return receipt("denied")
        reserved=reserve(dsn,key,reviewer_id=reviewer_id,confirmed=True)
        if reserved["status"]!="reserved" or reserved.get("replayed"):
            return reserved
        nonce=UUID(reserved["nonce"])
        assignment=reserved["assignment"]
        if not _still_allowed(dsn,key,reviewer_id,nonce,assignment):
            return mark_uncertain(dsn,key,reviewer_id=reviewer_id,nonce=nonce,confirmed=True)
        # Reservation has committed; no DB credentials or nonce authority is
        # delegated to the model. Only the trusted transport sees this envelope.
        response=exchange_once(assignment,str(nonce),reserved["deadline"])
        if response is None:
            return mark_uncertain(dsn,key,reviewer_id=reviewer_id,nonce=nonce,confirmed=True)
        return record(dsn,key,reviewer_id=reviewer_id,nonce=nonce,response=response,confirmed=True)
    except Exception as exc:
        logger.error("Mentor dispatch failed (%s)",type(exc).__name__)
        if nonce is not None:
            try:
                return mark_uncertain(dsn,key,reviewer_id=reviewer_id,nonce=nonce,confirmed=True)
            except Exception as recovery:
                logger.error("Mentor dispatch reconciliation unavailable (%s)",type(recovery).__name__)
        # A commit may have happened even if the database response was lost.
        # Do not report unsent work or automatically reserve again.
        return receipt("dispatch_unavailable",key)


def dispatch_https(dsn,key,endpoint,*,reviewer_id,confirmed=False,budget=45):
    """Explicit trusted local entry point; validate profile before consuming work."""
    try:
        from .mentor_supervisor import Endpoint, supervised
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or type(endpoint) is not Endpoint or type(budget) is not int
                or not 1<=budget<=120):
            return receipt("denied")
        endpoint.validate()
        return dispatch(dsn,key,lambda assignment,nonce,deadline:
            supervised(endpoint,assignment,nonce,deadline,budget=budget),
            reviewer_id=reviewer_id,confirmed=True)
    except Exception as exc:
        logger.error("Mentor endpoint rejected (%s)",type(exc).__name__)
        return receipt("dispatch_unavailable",key)
