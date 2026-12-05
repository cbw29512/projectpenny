"""Validation of immutable, bounded QC review requests."""
import logging
from .common import (ValidationLimits, canonical_bytes, canonical_sha256, digest, exact_object,
                     integer, relative_path, text, uuid_text)

logger = logging.getLogger(__name__)


def manifest_sha256(artifacts):
    """Hash sorted artifact descriptors, excluding the digest field itself."""
    ordered = sorted(artifacts, key=lambda row: row["relative_path"])
    return canonical_sha256(ordered)


def _validate(payload, limits, now):
    exact_object(payload, ("schema_version", "review_id", "task", "submission",
                           "artifacts", "acceptance_criteria", "deterministic_evidence"),
                 "review request")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise ValueError("Unsupported request schema")
    uuid_text(payload["review_id"], "review ID")
    task = exact_object(payload["task"], ("board", "task_id", "producer_assignee", "producer_run_id"), "task")
    text(task["board"], "board", 80, r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
    for key in ("task_id", "producer_assignee", "producer_run_id"):
        text(task[key], key, limits.max_text_chars)
    submission = exact_object(payload["submission"],
        ("revision", "manifest_sha256", "submitted_at", "contract_id", "contract_version"), "submission")
    digest(submission["revision"], "revision", (40, 64))
    digest(submission["manifest_sha256"], "manifest digest")
    if integer(submission["submitted_at"], "submission time") > now:
        raise ValueError("Submission timestamp is in the future")
    for key in ("contract_id", "contract_version"):
        text(submission[key], key, limits.max_text_chars)
    artifacts = payload["artifacts"]
    if not isinstance(artifacts, list) or not 1 <= len(artifacts) <= limits.max_artifacts:
        raise ValueError("Invalid artifact list")
    paths, total = set(), 0
    for artifact in artifacts:
        exact_object(artifact, ("relative_path", "sha256", "size_bytes", "kind"), "artifact")
        path = relative_path(artifact["relative_path"], limits)
        if path in paths:
            raise ValueError("Duplicate artifact path")
        paths.add(path)
        digest(artifact["sha256"], "artifact digest")
        size = integer(artifact["size_bytes"], "artifact size", limits.max_file_bytes)
        total += size
        if total > limits.max_total_bytes:
            raise ValueError("Package exceeds total byte limit")
        if artifact["kind"] not in ("source", "test", "document", "build-output"):
            raise ValueError("Invalid artifact kind")
    if manifest_sha256(artifacts) != submission["manifest_sha256"]:
        raise ValueError("Artifact manifest digest mismatch")
    criteria = payload["acceptance_criteria"]
    if not isinstance(criteria, list) or not 1 <= len(criteria) <= limits.max_criteria:
        raise ValueError("Invalid acceptance criteria")
    ids = set()
    for criterion in criteria:
        exact_object(criterion, ("id", "text"), "criterion")
        key = text(criterion["id"], "criterion ID", 80, r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
        text(criterion["text"], "criterion text", limits.max_text_chars)
        if key in ids:
            raise ValueError("Duplicate criterion ID")
        ids.add(key)
    checks = payload["deterministic_evidence"]
    if not isinstance(checks, list) or len(checks) > limits.max_checks:
        raise ValueError("Invalid deterministic evidence")
    seen = set()
    for check in checks:
        exact_object(check, ("check_id", "status", "evidence_sha256", "summary"), "deterministic check")
        key = text(check["check_id"], "check ID", 80, r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
        if key in seen or check["status"] not in ("passed", "failed", "not_run"):
            raise ValueError("Invalid or duplicate deterministic check")
        seen.add(key)
        if check["status"] == "not_run":
            if check["evidence_sha256"] is not None:
                raise ValueError("Unrun check cannot claim evidence digest")
        else:
            digest(check["evidence_sha256"], "check evidence digest")
        text(check["summary"], "check summary", limits.max_text_chars)
    if len(canonical_bytes(payload)) > limits.max_payload_bytes:
        raise ValueError("Review request exceeds payload limit")
    return payload


def validate_review_request(payload, *, limits, now):
    """Validate untrusted request data; log only error type, never private content."""
    try:
        if not isinstance(limits, ValidationLimits):
            raise ValueError("Explicit measured QC limits are required")
        integer(now, "current time")
        return _validate(payload, limits, now)
    except Exception as exc:
        logger.warning("QC request rejected (%s)", type(exc).__name__)
        raise
