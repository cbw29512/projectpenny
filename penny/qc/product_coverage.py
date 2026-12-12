"""Reusable trusted product contract coverage; no model-selected executors."""
import logging
from .adapter_config import AdapterConfig
from .common import relative_path, text
from .execution_criteria import validate_criterion_partition

logger = logging.getLogger(__name__)


def validate_product_coverage(policy, lane, *, limits, supported_checks,
                              mandatory_checks=frozenset(), mandatory_paths=frozenset()):
    """Check exact owner-approved criteria against installed trusted capabilities."""
    try:
        if (type(policy.model) is not AdapterConfig
                or type(policy.required_check_ids) is not frozenset
                or not policy.required_check_ids
                or len(policy.required_check_ids) > limits.max_checks
                or not mandatory_checks.issubset(policy.required_check_ids)
                or not policy.required_check_ids.issubset(supported_checks)):
            raise ValueError("Required product check coverage is not implemented")
        approved = dict(lane.criteria)
        if not approved or len(approved) != len(lane.criteria):
            raise ValueError("Missing or duplicate approved criteria")
        text(policy.principal, "independent reviewer principal", limits.max_text_chars)
        validate_criterion_partition(approved, policy.semantic_map,
                                     policy.execution_map, limits=limits)
        paths = lane.approved_paths
        if (type(paths) is not frozenset or not paths
                or not mandatory_paths.issubset(paths)
                or len(paths) > limits.max_artifacts):
            raise ValueError("Required product candidate is not in approved artifacts")
        for path in paths:
            relative_path(path, limits)
        for ids in policy.execution_map.values():
            if not set(ids).issubset(policy.required_check_ids):
                raise ValueError("Required execution criterion has no approved executor")
        # Reject unsatisfiable semantic maps before spending inference or
        # collecting a submission that the independent reviewer cannot inspect.
        for criterion_id, artifacts in policy.semantic_map.items():
            text(criterion_id, "semantic criterion ID", 80)
            if type(artifacts) is not list or not 1 <= len(artifacts) <= limits.max_artifacts:
                raise ValueError("Semantic criterion requires explicit artifacts")
            seen = set()
            for artifact in artifacts:
                path = relative_path(artifact, limits)
                if path not in paths or path in seen:
                    raise ValueError("Unapproved or duplicate semantic artifact")
                seen.add(path)
        return approved
    except Exception as exc:
        logger.warning("Product contract coverage refused (%s)", type(exc).__name__)
        raise
