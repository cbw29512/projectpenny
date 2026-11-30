"""Local evidence-to-mentor proposal; adapter deliberately has no live transport."""
import logging

from .sticker_lesson import report
from .mentor_contract import route, quarantine

logger = logging.getLogger(__name__)


def propose(dsn,parent,target,*,reviewer_id,available=False):
    """Only trusted local report may supply facts; no public/member input."""
    try:
        lesson = report(dsn,parent,target,reviewer_id=reviewer_id)
        return route(lesson,available=available)
    except Exception as exc:
        logger.error("Mentor proposal failed (%s)",type(exc).__name__)
        return {"status":"evidence_unavailable","assignment":None}


def rehearse(proposal, fixture_response):
    """Synthetic protocol rehearsal only: no live endpoint or tool invocation."""
    try:
        if (type(proposal) is not dict or set(proposal)!={"status","assignment"}
                or proposal["status"]!="mentor_proposed"):
            return None
        return quarantine(proposal["assignment"],fixture_response)
    except Exception as exc:
        logger.error("Mentor rehearsal failed (%s)",type(exc).__name__)
        return None
