"""Pure project review projection; no scheduling, storage or approval authority."""
import hashlib
import json
import logging
import re
from dataclasses import dataclass
from uuid import UUID

from penny.certification.state import Verdict

logger = logging.getLogger(__name__)
MAX_CRITERIA = 64
MAX_ATTEMPTS = 1024


@dataclass(frozen=True, slots=True)
class Criterion:
    key: str
    specification_sha256: str


@dataclass(frozen=True, slots=True)
class Plan:
    project_id: UUID
    revision_sha256: str
    criteria: tuple[Criterion, ...]


@dataclass(frozen=True, slots=True)
class Result:
    key: str
    verdict: Verdict
    evidence_sha256: str


@dataclass(frozen=True, slots=True)
class Attempt:
    sequence: int
    plan_sha256: str
    reviewer_id: UUID
    reviewed_at: int
    results: tuple[Result, ...]


def _sha(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _uuid(value):
    return type(value) is UUID and value.int != 0


def plan_digest(plan):
    """Bind reviews to a fixed project, revision and ordered criteria specification."""
    if (type(plan) is not Plan or not _uuid(plan.project_id)
            or not _sha(plan.revision_sha256) or type(plan.criteria) is not tuple
            or not 1 <= len(plan.criteria) <= MAX_CRITERIA):
        raise ValueError("invalid certification plan")
    keys = set()
    for c in plan.criteria:
        if (type(c) is not Criterion or type(c.key) is not str
                or re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", c.key) is None
                or c.key in keys or not _sha(c.specification_sha256)):
            raise ValueError("invalid or duplicate criterion")
        keys.add(c.key)
    data = [str(plan.project_id), plan.revision_sha256,
            [[c.key, c.specification_sha256] for c in plan.criteria]]
    return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()


def _attempt_result(attempt, sequence, digest, keys, last_at):
    if (type(attempt) is not Attempt or type(attempt.sequence) is not int
            or attempt.sequence != sequence or attempt.plan_sha256 != digest
            or not _uuid(attempt.reviewer_id) or type(attempt.reviewed_at) is not int
            or not max(1, last_at) <= attempt.reviewed_at <= 2**53-1
            or type(attempt.results) is not tuple
            or len(attempt.results) > len(keys)):
        raise ValueError("invalid review chronology or binding")
    seen = set()
    failed = 0
    for result in attempt.results:
        if (type(result) is not Result or type(result.key) is not str
                or result.key not in keys or result.key in seen
                or type(result.verdict) is not Verdict or not _sha(result.evidence_sha256)):
            raise ValueError("invalid or duplicate criterion review")
        seen.add(result.key)
        failed += int(result.verdict is Verdict.FAIL)
    status = "FAIL" if failed else "PASS" if seen == keys else "NOT_TESTED"
    return {"attempt": sequence, "reviewed_at": attempt.reviewed_at,
            "status": status, "checked": len(seen), "failed": failed,
            "required": len(keys)}


def project_scorecard(plan, history):
    """Summarize one revision's complete trusted review history.

    A digest binds evidence but does not establish its provenance. Callers
    must authenticate reviewers, verify evidence and retain append-only history.
    Invalid input raises; a UI must show unavailable, never a positive verdict.
    """
    try:
        digest = plan_digest(plan)
        if type(history) is not tuple or len(history) > MAX_ATTEMPTS:
            raise ValueError("invalid review history")
        keys = {c.key for c in plan.criteria}
        rows = []
        last_at = 0
        for sequence, attempt in enumerate(history, 1):
            row = _attempt_result(attempt, sequence, digest, keys, last_at)
            rows.append(row)
            last_at = row["reviewed_at"]
        latest = rows[-1] if rows else None
        return {"project_id": str(plan.project_id), "revision_sha256": plan.revision_sha256,
                "plan_sha256": digest, "status": latest["status"] if latest else "NOT_TESTED",
                "required": len(keys), "latest": latest, "attempts": rows,
                "failed_attempts": sum(r["status"] == "FAIL" for r in rows)}
    except Exception as exc:
        logger.warning("Project certification rejected (%s)", type(exc).__name__)
        raise
