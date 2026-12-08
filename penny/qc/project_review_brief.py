"""Bind approved project context to the exact existing semantic criteria.

Only protected deployment policy may supply this brief. It is context for
inspection, not independent evidence, a checker registry or a release waiver.
"""
import logging

from .common import canonical_bytes, exact_object, text

logger = logging.getLogger(__name__)
SCHEMA = "penny.project-review-brief/v1"
CONTEXT_FIELDS = ("product", "domain", "audience", "intended_use", "applicable_standard")
# Existing remote client/proxy enforce this bound; do not increase it here.
WIRE_MAX_CHARS = 4000


def contextualize_criteria(brief, *, task_id, contract_id, contract_version,
                          criteria, semantic_ids, limits):
    """Compile one immutable, task/contract-scoped inspection requirement."""
    try:
        exact_object(brief, ("schema","task_id","contract_id","contract_version",
                             *CONTEXT_FIELDS), "project review brief")
        if (brief["schema"] != SCHEMA or
                (brief["task_id"],brief["contract_id"],brief["contract_version"]) !=
                (task_id,contract_id,contract_version)):
            raise ValueError("Foreign project review brief")
        cap = min(limits.max_text_chars, WIRE_MAX_CHARS)
        context = {field:text(brief[field],field,cap) for field in CONTEXT_FIELDS}
        if type(criteria) is not tuple or not 1 <= len(criteria) <= limits.max_criteria:
            raise ValueError("Missing approved project criteria")
        if type(semantic_ids) is not frozenset or not semantic_ids:
            raise ValueError("Project brief requires semantic criteria")
        result, seen = [], set()
        prefix = ("Approved project context (not evidence): "
                  + canonical_bytes(context).decode("utf-8")
                  + ". Evaluate only this requirement: ")
        for pair in criteria:
            if type(pair) is not tuple or len(pair) != 2:
                raise ValueError("Invalid criterion pair")
            key, requirement = pair
            text(key,"criterion ID",80,r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
            text(requirement,"approved requirement",limits.max_text_chars)
            if key in seen:
                raise ValueError("Duplicate project criterion")
            seen.add(key)
            # Keep executable checks unchanged. Semantic context is included in
            # the archived request and the existing proxy criterion digest.
            if key in semantic_ids:
                requirement = text(prefix+requirement,"contextualized requirement",cap)
            result.append((key,requirement))
        if not semantic_ids.issubset(seen):
            raise ValueError("Project brief references unknown criterion")
        return tuple(result)
    except Exception as exc:
        logger.warning("Project review brief refused (%s)",type(exc).__name__)
        raise
