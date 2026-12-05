"""Owner-defined execution criteria: a model cannot prove a test ran."""
import logging

from .common import canonical_sha256, text
from .execution_evidence import check_reference

logger = logging.getLogger(__name__)


def execution_criteria_reference(records):
    """Hash the complete, sorted set of trusted check references."""
    return "sha256:" + canonical_sha256([
        {"check_id": row["check_id"], "reference": check_reference(row)}
        for row in sorted(records, key=lambda item: item["check_id"])])


def validate_criterion_partition(approved, semantic_map, execution_map, *, limits):
    """Every criterion must have exactly one explicit evidence type."""
    if any(type(row) is not dict for row in (approved, semantic_map, execution_map)):
        raise ValueError("Owner criterion maps must be objects")
    semantic_ids, execution_ids = set(semantic_map), set(execution_map)
    if (semantic_ids & execution_ids or semantic_ids | execution_ids != set(approved)
            or len(approved) > limits.max_criteria):
        raise ValueError("Owner criterion maps must form an exact disjoint partition")
    for criterion_id, ids in execution_map.items():
        text(criterion_id, "execution criterion ID", 80)
        if type(ids) is not list or not 1 <= len(ids) <= limits.max_checks:
            raise ValueError("Execution criterion needs explicit check IDs")
        for key in ids:
            text(key, "required check ID", 80)
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate required check ID")
    return frozenset(execution_ids)


def verify_execution_criteria(result, records, execution_map, *, required_check_ids):
    """Use only previously verified independent execution records.

    A missing record is invalid; a trusted not_run record represents a blocked
    criterion. Global required checks can exist outside the criterion mapping.
    """
    try:
        indexed = {row["check_id"]: row for row in records}
        results = {row["criterion_id"]: row for row in result["criteria_results"]}
        for criterion_id, ids in execution_map.items():
            if not set(ids).issubset(required_check_ids):
                raise ValueError("Execution criterion references non-required check")
            if not set(ids).issubset(indexed):
                raise ValueError("Execution criterion lacks a trusted check record")
            checks = [indexed[key] for key in ids]
            states = {row["status"] for row in checks}
            status = "violated" if "failed" in states else (
                "blocked" if "not_run" in states else "satisfied")
            expected = results[criterion_id]
            if (expected["status"] != status
                    or expected["evidence_ref"] != execution_criteria_reference(checks)):
                raise ValueError("Criterion result contradicts independent execution evidence")
        return True
    except Exception as exc:
        logger.warning("QC execution criterion rejected (%s)", type(exc).__name__)
        raise
