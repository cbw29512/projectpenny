"""Bounded receiver orchestration; only a trusted adapter may supply an executor."""
import logging
import time

from .mentor_receiver import receive, finish, recover_expired
from .mentor_wire import open_request

logger = logging.getLogger(__name__)


def process(directory,key,packet,executor,*,clock=time.time):
    """Authenticate, reserve, execute once, persist, then return the signed reply.

    The callable is trusted local code, never selected by a request. It receives
    only the validated assignment and deadline, not the shared signing key,
    storage path or administrative permissions. No production executor exists.
    """
    try:
        now=int(clock())
        # Unauthenticated traffic must not even trigger a database mutation.
        if open_request(key,packet,now=now) is None:
            return {"status":"rejected"}
        if recover_expired(directory,now=now) is None:
            return {"status":"unavailable"}
        result=receive(directory,key,packet,now=now)
        if result["status"]!="accepted":
            return result
        request=result["request"]
        try:
            # Recheck time after committing the reservation, before execution.
            if int(clock())>=request["deadline"]:
                recover_expired(directory,now=int(clock()))
                return {"status":"uncertain"}
            response=executor(request["assignment"],request["deadline"])
        except Exception as exc:
            # A failed callable may have performed work. Never retry it here.
            logger.warning("Mentor executor uncertain (%s)",type(exc).__name__)
            response=None
        now=int(clock())
        if now>=request["deadline"]:
            recover_expired(directory,now=now)
            return {"status":"uncertain"}
        return finish(directory,key,packet,response,now=now)
    except Exception as exc:
        logger.error("Mentor processing failed (%s)",type(exc).__name__)
        return {"status":"unavailable"}
