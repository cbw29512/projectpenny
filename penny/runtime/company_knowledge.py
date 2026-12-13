"""Private archive record validation and role-scoped learning projection.

This module does not create a ledger, train a model, or authorize actions.
The trusted archive adapter supplies authenticated records and verified digests.
Never pass arbitrary model output as the verified digest set.
"""
from dataclasses import dataclass
import logging

from penny.qc.common import canonical_sha256, digest, exact_object, integer, text

logger = logging.getLogger(__name__)
ROLES = frozenset(("research", "penny", "qc"))
# QC gets technical/review lessons only; not sales pressure or strategy.
AUDIENCES = {
    "proposal_decision": frozenset(("research", "penny")),
    "commercial_outcome": frozenset(("research", "penny")),
    "review_defect": ROLES,
    "verified_recovery": ROLES,
}
FIELDS = ("record_id", "task_id", "run_id", "actor", "kind", "recorded_at",
          "revision_sha256", "evidence_sha256", "topic", "lesson",
          "supersedes")


@dataclass(frozen=True)
class LearningRecord:
    """Immutable private record; not a new task or permission grant."""

    record_id: str
    task_id: str
    run_id: str
    actor: str
    kind: str
    recorded_at: int
    revision_sha256: str
    evidence_sha256: str
    topic: str
    lesson: str
    supersedes: str | None


def validated_learning(records, *, verified_record_digests, now, max_records):
    """Validate exact records against independently supplied archive receipts.

    Corrections are append-only; reject forks and cross-topic supersession.
    The adapter must provide a complete authorized slice with its ancestry.
    """
    try:
        integer(now, "current time")
        integer(max_records, "record limit")
        if not isinstance(records, (list, tuple)) or len(records) > max_records:
            raise ValueError("Invalid or oversized learning slice")
        if not isinstance(verified_record_digests, (set, frozenset)):
            raise ValueError("Missing trusted archive receipts")
        seen, superseded = {}, set()
        for row in records:
            exact_object(row, FIELDS, "learning record")
            for key in ("record_id", "task_id", "run_id", "topic"):
                text(row[key], key, 160)
            text(row["lesson"], "lesson", 2000)
            for key in ("revision_sha256", "evidence_sha256"):
                digest(row[key], key)
            integer(row["recorded_at"], "recorded time", now)
            if row["actor"] not in ROLES or row["kind"] not in AUDIENCES:
                raise ValueError("Invalid learning role or kind")
            if row["kind"] in ("proposal_decision", "commercial_outcome") and row["actor"] != "penny":
                raise ValueError("Business record must originate with Penny")
            if row["kind"] == "review_defect" and row["actor"] != "qc":
                raise ValueError("Review finding must originate with QC")
            if canonical_sha256(row) not in verified_record_digests:
                raise ValueError("Learning receipt missing")
            rid, parent = row["record_id"], row["supersedes"]
            if rid in seen:
                raise ValueError("Duplicate learning record")
            if parent is not None:
                text(parent, "superseded record", 160)
                old = seen.get(parent)
                if old is None or parent in superseded:
                    raise ValueError("Missing or conflicting correction ancestry")
                if (old.topic, old.kind, old.task_id, old.actor) != (
                        row["topic"], row["kind"], row["task_id"], row["actor"]):
                    raise ValueError("Correction crosses record scope")
                if old.recorded_at > row["recorded_at"]:
                    raise ValueError("Correction predates original")
                superseded.add(parent)
            seen[rid] = LearningRecord(**row)
        return tuple(row for rid, row in seen.items() if rid not in superseded)
    except Exception as exc:
        logger.warning("Company learning slice rejected (%s)", type(exc).__name__)
        raise


def relevant_lessons(records, *, role, allowed_topics, limit):
    """Return relevant records only. The caller enforces task-level access.

    Lesson text is untrusted evidence/context, not executable instructions.
    QC receives no business decision or financial outcome records.
    """
    try:
        integer(limit, "lesson limit")
        if role not in ROLES or not isinstance(allowed_topics, (set, frozenset)):
            raise ValueError("Missing authorized learning scope")
        if not isinstance(records, tuple) or any(type(r) is not LearningRecord for r in records):
            raise ValueError("Expected validated learning records")
        selected = [r for r in records if r.topic in allowed_topics and role in AUDIENCES[r.kind]]
        return tuple(sorted(selected, key=lambda r: (r.recorded_at, r.record_id),
                            reverse=True)[:limit])
    except Exception as exc:
        logger.warning("Company learning projection rejected (%s)", type(exc).__name__)
        raise
