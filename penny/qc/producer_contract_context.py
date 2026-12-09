"""Expose only the owner-approved deliverable contract to a bound producer."""
import logging

from .common import canonical_bytes, relative_path, text

logger = logging.getLogger(__name__)
MAX_CONTEXT_BYTES = 16000


def render_producer_contract(policy):
    """A producer sees what to deliver, never the private reviewer inputs."""
    try:
        lane, limits = policy.submission, policy.limits
        if not 1 <= len(lane.criteria) <= limits.max_criteria:
            raise ValueError("Invalid producer criterion count")
        if not 1 <= len(lane.approved_paths) <= limits.max_artifacts:
            raise ValueError("Invalid producer deliverable count")
        criteria = []
        for key, value in lane.criteria:
            criteria.append({"id":text(key,"criterion ID",80,r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}"),
                             "text":text(value,"criterion text",limits.max_text_chars)})
        if len({row["id"] for row in criteria}) != len(criteria):
            raise ValueError("Duplicate producer criteria")
        payload = {"contract_id":text(lane.contract_id,"contract ID",limits.max_text_chars),
                   "contract_version":text(lane.contract_version,"contract version",limits.max_text_chars),
                   "required_deliverables":sorted(relative_path(p,limits) for p in lane.approved_paths),
                   "acceptance_criteria":criteria}
        result = ("Current owner-approved production contract. Use these criteria and relative "
                  "deliverable paths as the acceptance scope if older card instructions differ. "
                  "Preserve unrelated safety, budget and authorization restrictions. "
                  "Reuse existing valid artifacts; do not fabricate tests or approval. "
                  "When complete, request native independent review. "
                  "Do not self-approve.\n"+canonical_bytes(payload).decode("utf-8"))
        if len(result.encode("utf-8")) > MAX_CONTEXT_BYTES:
            raise ValueError("Producer contract exceeds context budget")
        return result
    except Exception as exc:
        logger.warning("Producer contract projection refused (%s)",type(exc).__name__)
        raise
