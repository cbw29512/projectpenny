"""Trusted private prototype inspection; advisory, never quality approval."""
import logging
from penny.guardian.policy import authorize
from penny.guardian.state import Actor, Capability
from penny.memory.review import _valid_id
from penny.scheduler.storage_db import locked
from .workshop_intake import read_locked
from .requirement_coverage import inspect_coverage

logger = logging.getLogger(__name__)


def inspect_requirements(dsn, task_id, requirements):
    """Bind literal findings to the exact integrity-checked stored artifact."""
    try:
        if not _valid_id(task_id):
            raise ValueError("invalid prototype identifier")
        if not authorize(Actor.ADMIN, Capability.REVIEW_BUSINESS_EXPERIMENT).allowed:
            return None
        with locked(dsn) as (conn, _, now):
            record = read_locked(conn, task_id, now)
            if not record or record["status"] != "private_prototype":
                return None
            artifact = record["artifact"]
            result = inspect_coverage(artifact["content"], requirements)
            if result["content_sha256"] != artifact["content_sha256"]:
                return None
            result["task_id"] = str(task_id)
            result["research_gaps"] = [
                finding["key"] for finding in result["findings"]
                if finding["status"] == "not_detected"]
            result["next_step"] = ("review_missing_requirements" if result["research_gaps"]
                                   else "independent_semantic_review")
            return result
    except Exception as exc:
        logger.error("Private prototype inspection failed (%s)", type(exc).__name__)
        raise
